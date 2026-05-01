import logging
import os
import warnings
from dataclasses import dataclass
from typing import Optional, Tuple

import chess
import cv2
import numpy as np
import skimage.measure
import skimage.morphology
import torch
import torch.nn as nn
import torchvision
from PIL import Image, ImageOps
from torchvision import models
from torchvision.transforms import functional, v2

logger = logging.getLogger(__name__)

BBOX_IMAGE_SIZE = 512
BOARD_PIXEL_WIDTH = 256
SQUARE_SIZE = BOARD_PIXEL_WIDTH // 8
ROTATIONS = [0, 90, 180, 270]
PIECE_TYPES = [
    chess.Piece(chess.PAWN, chess.WHITE),
    chess.Piece(chess.KNIGHT, chess.WHITE),
    chess.Piece(chess.BISHOP, chess.WHITE),
    chess.Piece(chess.ROOK, chess.WHITE),
    chess.Piece(chess.QUEEN, chess.WHITE),
    chess.Piece(chess.KING, chess.WHITE),
    chess.Piece(chess.PAWN, chess.BLACK),
    chess.Piece(chess.KNIGHT, chess.BLACK),
    chess.Piece(chess.BISHOP, chess.BLACK),
    chess.Piece(chess.ROOK, chess.BLACK),
    chess.Piece(chess.QUEEN, chess.BLACK),
    chess.Piece(chess.KING, chess.BLACK),
    None,
]
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def to_rgb_tensor(img):
    if isinstance(img, Image.Image):
        img = v2.PILToTensor()(img)

    ch, _, _ = img.shape
    if ch not in [1, 3, 4]:
        raise ValueError("Channel dimension must be 1, 3 or 4")
    if img.dtype != torch.uint8:
        raise TypeError("Image must be of type uint8")

    img = img.float() / 255.0
    if ch == 4:
        img = img[:3, :, :]
    if ch == 1:
        img = img.repeat(3, 1, 1)
    return img


class MinMaxMeanNormalization(torch.nn.Module):
    def forward(self, tensor):
        tensor_min = tensor.min()
        tensor_max = tensor.max()
        if tensor_min >= tensor_max:
            return torch.zeros_like(tensor)
        tensor = (tensor - tensor_min) / (tensor_max - tensor_min)
        tensor -= tensor.mean()
        if torch.isnan(tensor).any():
            logger.warning("Encountered NaN in MinMaxMeanNormalization")
            tensor = torch.zeros_like(tensor)
        return tensor


class AddGaussianNoise(torch.nn.Module):
    def __init__(self, mean=0.0, std=1.0, scale_to_input_range=False):
        super().__init__()
        self.std = std
        self.mean = mean
        self.scale_to_input_range = scale_to_input_range

    def forward(self, tensor):
        std = self.std
        mean = self.mean
        if self.scale_to_input_range:
            input_range = tensor.max() - tensor.min()
            std *= input_range
            mean *= input_range
        return tensor + torch.randn_like(tensor) * std + mean


def pad(img: Image.Image, x, y):
    x = int(x)
    y = int(y)
    new_img = Image.new("RGB", (img.width + x * 2, img.height + y * 2), "white")
    new_img.paste(img.convert("RGB"), (x, y))
    return new_img


def square_to_idx(square: int) -> int:
    return (square % 8) + (7 - (square // 8)) * 8


def chess_board_to_tensor(board: chess.Board):
    result = torch.zeros(64, len(PIECE_TYPES))
    for square in chess.SQUARES:
        sq_idx = square_to_idx(square)
        for idx, piece in enumerate(PIECE_TYPES):
            if piece is None:
                result[sq_idx, idx] = 1.0
            elif board.piece_at(square) == piece:
                result[sq_idx, idx] = 1.0
                break
    return result


def tensor_to_chess_board(tensor: torch.Tensor):
    board = chess.Board(None)
    for square in chess.SQUARES:
        index = tensor[square_to_idx(square)].argmax().item()
        if PIECE_TYPES[index] is not None:
            board.set_piece_at(square, PIECE_TYPES[index])
    return board


def flip_color(tensor: torch.Tensor):
    flipped = torch.zeros_like(tensor)
    for square in chess.SQUARES:
        sq_idx = square_to_idx(square)
        for idx, piece in enumerate(PIECE_TYPES):
            if piece is None:
                flipped[sq_idx, idx] = tensor[sq_idx, idx]
            else:
                other_piece_i = PIECE_TYPES.index(
                    chess.Piece(
                        piece.piece_type,
                        chess.BLACK if piece.color == chess.WHITE else chess.WHITE,
                    )
                )
                flipped[sq_idx, other_piece_i] = tensor[sq_idx, idx]
    return flipped


def rotate_board_tensor(tensor: torch.Tensor):
    mirrored = torch.zeros_like(tensor)
    for square in chess.SQUARES:
        sq_idx = square_to_idx(square)
        mirrored_sq_idx = 7 - (sq_idx % 8) + (7 - (sq_idx // 8)) * 8
        mirrored[mirrored_sq_idx, :] = tensor[sq_idx, :]
    return mirrored


default_board_transforms = torch.nn.Sequential(
    v2.ToDtype(torch.float32),
    v2.Resize(
        size=(BOARD_PIXEL_WIDTH, BOARD_PIXEL_WIDTH),
        interpolation=v2.InterpolationMode.BICUBIC,
    ),
    MinMaxMeanNormalization(),
)

augment_board_transforms = torch.nn.Sequential(
    v2.RandomApply([AddGaussianNoise(std=0.1, scale_to_input_range=True)], p=0.4),
    v2.RandomApply(
        [v2.ElasticTransform(alpha=30.0), v2.ElasticTransform(alpha=40.0)], p=0.4
    ),
    v2.RandomGrayscale(p=0.4),
    v2.RandomPosterize(bits=2, p=0.2),
    v2.RandomApply(
        [v2.ColorJitter(brightness=0.9, contrast=(0.1, 1.5), hue=0.3)], p=0.3
    ),
    v2.RandomApply([v2.GaussianBlur(kernel_size=(3, 3))], p=0.2),
    v2.RandomApply([v2.GaussianBlur(kernel_size=(5, 5))], p=0.1),
    v2.RandomAdjustSharpness(sharpness_factor=10, p=0.1),
    v2.RandomEqualize(p=0.8),
)


class ChessBoardBBox(nn.Module):
    def __init__(self):
        super().__init__()
        self.model = models.segmentation.lraspp_mobilenet_v3_large(
            weights=None,
            weights_backbone=None,
        )
        self.model.classifier = models.segmentation.lraspp.LRASPPHead(40, 960, 1, 128)

    def forward(self, img):
        return self.model(img)["out"]


class ChessExistence(nn.Module):
    def __init__(self):
        super().__init__()
        self.model = models.regnet_x_800mf(weights=None)
        self.model.fc = torch.nn.LazyLinear(out_features=1)

    def forward(self, x):
        return self.model(x)


class ImageRotation(nn.Module):
    def __init__(self):
        super().__init__()
        self.model = models.regnet_x_800mf(weights=None)
        self.model.fc = torch.nn.LazyLinear(out_features=len(ROTATIONS))

    def forward(self, x):
        return self.model(x)


class OrientationModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.model = nn.Sequential(
            torch.nn.Flatten(),
            torch.nn.LazyLinear(out_features=256),
            nn.ReLU(),
            torch.nn.LazyLinear(out_features=128),
            nn.ReLU(),
            torch.nn.LazyLinear(out_features=16),
            nn.ReLU(),
            torch.nn.LazyLinear(out_features=1),
        )

    def forward(self, x):
        return self.model(x)


class ChessRec(nn.Module):
    def __init__(self):
        super().__init__()
        self.tile = models.regnet_x_800mf(weights=None)
        self.tile.fc = nn.Sequential(
            torch.nn.LazyLinear(out_features=512),
            nn.ReLU(),
        )
        self.full = models.regnet_x_800mf(weights=None)
        self.full.fc = nn.Sequential(
            torch.nn.LazyLinear(out_features=512),
            nn.ReLU(),
        )
        self.dense = nn.Sequential(
            torch.nn.LazyLinear(out_features=768),
            nn.ReLU(),
            torch.nn.LazyLinear(out_features=512),
            nn.ReLU(),
            torch.nn.LazyLinear(out_features=len(PIECE_TYPES)),
        )

    def forward(self, img):
        batch_size, ch, h, w = img.shape
        assert h == BOARD_PIXEL_WIDTH and w == BOARD_PIXEL_WIDTH and ch == 3

        x = img.unfold(2, SQUARE_SIZE, SQUARE_SIZE).unfold(3, SQUARE_SIZE, SQUARE_SIZE)
        x = x.permute(0, 2, 3, 1, 4, 5)
        x = x.reshape(batch_size * 64, ch, SQUARE_SIZE, SQUARE_SIZE)
        x = self.tile(x)
        x = x.reshape(batch_size, 64, -1)

        z = self.full(img).reshape(batch_size, 1, -1).expand(-1, 64, -1)
        x = torch.cat((x, z), dim=-1).reshape(batch_size * 64, -1)
        x = self.dense(x)
        return x.reshape(batch_size, 64, len(PIECE_TYPES))


def get_bbox(model, img: torch.Tensor):
    model.eval()
    model.to(DEVICE)
    with torch.no_grad():
        img = img.unsqueeze(0)
        mask = torch.where(model(img.to(DEVICE)) < 0.5, 0.0, 1.0).cpu().squeeze(1)
        mask = mask.to(bool).numpy()
        labelled = skimage.measure.label(mask)
        regions = skimage.measure.regionprops(labelled)
        size = max([region.area for region in regions] + [1])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            mask = skimage.morphology.remove_small_objects(mask, min_size=size - 1)
        mask = torch.tensor(mask).to(float)
        if len(torch.nonzero(mask)) == 0:
            return None
        output_box = torchvision.ops.masks_to_boxes(mask)
    model.train()
    return output_box.squeeze(0)


class SomeModel:
    def __init__(self, model_class: type, model_path: str) -> None:
        self.model = None
        self.model_class = model_class
        self.model_path = model_path

    def get(self):
        if self.model is None:
            self.model = self.model_class()
            self.model.load_state_dict(
                torch.load(self.model_path, map_location=torch.device("cpu"))
            )
            self.model.to(DEVICE)
            self.model.eval()
        return self.model


@dataclass
class FenResult:
    fen: Optional[str] = None
    cropped_image: Optional[Image.Image] = None
    board_bbox: Optional[Tuple[int, int, int, int]] = None
    image_rotation_angle: Optional[int] = None
    board_is_flipped: Optional[bool] = None


class ImageToFenBackend:
    """Self-contained inference wrapper using Image-to-FEN-Converter weights."""

    def __init__(self):
        self.repo_root = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "third_party",
            "Image-to-FEN-Converter",
        )
        models_dir = os.path.join(self.repo_root, "models")
        self._available = None
        self._import_error = None
        self._existence = SomeModel(
            ChessExistence,
            os.path.join(models_dir, "best_model_existence_0.998_2024-04-16-23-44-48.pth"),
        )
        self._bbox = SomeModel(
            ChessBoardBBox,
            os.path.join(models_dir, "best_model_bbox_0.958_2024-01-28-22-49-40.pth"),
        )
        self._image_rotation = SomeModel(
            ImageRotation,
            os.path.join(models_dir, "best_model_image_rotation_0.996_2024-04-14-22-59-55.pth"),
        )
        self._fen = SomeModel(
            ChessRec,
            os.path.join(models_dir, "best_model_fen_0.943_2024-04-19-09-31-24.pth"),
        )
        self._orientation = SomeModel(
            OrientationModel,
            os.path.join(models_dir, "best_model_orientation_0.987_2024-02-04-17-34-05.pth"),
        )
        self.last_board_bbox: Optional[Tuple[int, int, int, int]] = None
        self.last_board_is_flipped: Optional[bool] = None

    def is_available(self) -> bool:
        if self._available is not None:
            return self._available

        required = [
            self.repo_root,
            self._existence.model_path,
            self._bbox.model_path,
            self._image_rotation.model_path,
            self._fen.model_path,
            self._orientation.model_path,
        ]
        missing = [path for path in required if not os.path.exists(path)]
        if missing:
            self._import_error = FileNotFoundError(f"Missing Image-to-FEN assets: {missing[0]}")
            self._available = False
            return False

        self._available = True
        return True

    def get_last_error(self) -> Optional[Exception]:
        return self._import_error

    def recognize(
        self,
        image: np.ndarray,
        num_tries: int = 4,
        auto_rotate_image: bool = True,
        auto_rotate_board: bool = True,
    ) -> Tuple[Optional[str], Optional[np.ndarray]]:
        self.last_board_bbox = None
        self.last_board_is_flipped = None
        if not self.is_available():
            return None, None

        try:
            img = self._numpy_to_pil(image).convert("RGB")
            result = self._get_fen(
                img,
                num_tries=num_tries,
                auto_rotate_image=auto_rotate_image,
                auto_rotate_board=auto_rotate_board,
            )
            if result is None or result.fen is None:
                return None, None

            self.last_board_bbox = result.board_bbox
            self.last_board_is_flipped = result.board_is_flipped

            cropped = None
            if result.cropped_image is not None:
                cropped = np.array(result.cropped_image.convert("RGB"))
            return result.fen, cropped
        except Exception as exc:
            self._import_error = exc
            logger.warning("Image-to-FEN backend failed: %s", exc)
            return None, None

    @staticmethod
    def _numpy_to_pil(image: np.ndarray) -> Image.Image:
        if len(image.shape) == 3 and image.shape[2] == 4:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
        else:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    @torch.no_grad()
    def _check_for_chess_existence(self, img: Image.Image) -> bool:
        img_tensor = to_rgb_tensor(img)
        img_tensor = functional.resize(img_tensor, [BBOX_IMAGE_SIZE, BBOX_IMAGE_SIZE])
        img_tensor = MinMaxMeanNormalization()(img_tensor).to(DEVICE)
        output = self._existence.get()(img_tensor.unsqueeze(0)).squeeze(0)
        return output.cpu().item() > 0.5

    @torch.no_grad()
    def _crop_to_chessboard(
        self,
        img: Image.Image,
        max_num_tries=10,
    ) -> Tuple[Optional[Image.Image], Optional[Tuple[int, int, int, int]]]:
        original_width = img.width
        original_height = img.height
        pad_x = int(img.width * 0.05)
        pad_y = int(img.height * 0.05)
        img = pad(img, pad_x, pad_y)
        origin_x = 0
        origin_y = 0

        for _ in range(max_num_tries):
            if img.width == 0 or img.height == 0:
                return None, None

            img_tensor = to_rgb_tensor(img)
            img_tensor = functional.resize(img_tensor, [BBOX_IMAGE_SIZE, BBOX_IMAGE_SIZE])
            img_tensor = MinMaxMeanNormalization()(img_tensor)

            bbox = get_bbox(self._bbox.get(), img_tensor)
            if bbox is None:
                return None, None

            x1, y1, x2, y2 = bbox
            x_factor = img.width / BBOX_IMAGE_SIZE
            y_factor = img.height / BBOX_IMAGE_SIZE
            x1 = int((x1 * x_factor).clamp(0, img.width - 1))
            x2 = int((x2 * x_factor).clamp(0, img.width - 1))
            y1 = int((y1 * y_factor).clamp(0, img.height - 1))
            y2 = int((y2 * y_factor).clamp(0, img.height - 1))

            new_width = x2 - x1
            new_height = y2 - y1
            if new_width / img.width > 0.7 and new_height / img.height > 0.7:
                abs_bbox = (
                    origin_x + x1 - pad_x,
                    origin_y + y1 - pad_y,
                    origin_x + x2 - pad_x,
                    origin_y + y2 - pad_y,
                )
                abs_bbox = (
                    max(0, min(original_width, abs_bbox[0])),
                    max(0, min(original_height, abs_bbox[1])),
                    max(0, min(original_width, abs_bbox[2])),
                    max(0, min(original_height, abs_bbox[3])),
                )
                return img.crop((x1, y1, x2, y2)), abs_bbox

            x_addition = new_width * 0.1
            y_addition = new_height * 0.1
            x1 = max(int(x1 - x_addition), 0)
            x2 = min(int(x2 + x_addition), img.width)
            y1 = max(int(y1 - y_addition), 0)
            y2 = min(int(y2 + y_addition), img.height)
            img = img.crop((x1, y1, x2, y2))
            origin_x += x1
            origin_y += y1

        return None, None

    @torch.no_grad()
    def _board_image_rotation(self, img: Image.Image) -> int:
        input_img = default_board_transforms(to_rgb_tensor(img)).to(DEVICE)
        pred = self._image_rotation.get()(input_img.unsqueeze(0)).cpu().squeeze(0).argmax().item()
        return pred

    @torch.no_grad()
    def _is_board_flipped(self, board: chess.Board, no_rotate_bias=0.2) -> bool:
        board_tensor = chess_board_to_tensor(board)
        output = self._orientation.get()(board_tensor.unsqueeze(0).to(DEVICE)).squeeze(0).cpu()
        return output.item() - no_rotate_bias > 0.5

    @torch.no_grad()
    def _rotate_board(self, board: chess.Board) -> chess.Board:
        return tensor_to_chess_board(rotate_board_tensor(chess_board_to_tensor(board)))

    @torch.no_grad()
    def _get_board_from_cropped_img(self, img: Image.Image, num_tries=8) -> Optional[chess.Board]:
        if img.width < 32 or img.height < 32:
            return None

        img_tensor = to_rgb_tensor(img).to(DEVICE)
        summed_output = None
        tries = 0
        while tries < num_tries:
            input_tensor = img_tensor
            if tries >= 2:
                input_tensor = augment_board_transforms(input_tensor)

            color_flipped = tries % 2 == 1
            if color_flipped:
                input_tensor = -input_tensor

            input_tensor = default_board_transforms(input_tensor)
            if input_tensor.isnan().any():
                continue

            output = self._fen.get()(input_tensor.unsqueeze(0)).squeeze(0).clamp(0, 1)
            if color_flipped:
                output = flip_color(output)

            summed_output = output if summed_output is None else summed_output + output
            tries += 1

        if summed_output is None:
            return None

        board = tensor_to_chess_board(summed_output.cpu())
        return None if board.occupied == 0 else board

    def _get_fen(
        self,
        img: Image.Image,
        num_tries=6,
        auto_rotate_image=True,
        auto_rotate_board=True,
    ) -> Optional[FenResult]:
        if not self._check_for_chess_existence(img):
            return None

        result = FenResult()
        result.cropped_image, result.board_bbox = self._crop_to_chessboard(img, max_num_tries=num_tries)
        if result.cropped_image is None:
            return result

        result.image_rotation_angle = self._board_image_rotation(result.cropped_image)
        if auto_rotate_image:
            result.cropped_image = result.cropped_image.rotate(
                -ROTATIONS[result.image_rotation_angle],
                expand=True,
            )
            if ROTATIONS[result.image_rotation_angle] == 180:
                result.cropped_image = ImageOps.mirror(result.cropped_image)

        board = self._get_board_from_cropped_img(result.cropped_image, num_tries=num_tries)
        if board is None:
            return result

        result.board_is_flipped = self._is_board_flipped(board)
        if auto_rotate_board and result.board_is_flipped:
            board = self._rotate_board(board)

        result.fen = board.fen()
        return result

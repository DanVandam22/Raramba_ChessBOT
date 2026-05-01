import os

block_cipher = None
project_root = os.path.dirname(os.path.abspath(SPEC))

a = Analysis(
    ['main.py'],
    pathex=[project_root],
    binaries=[('stockfish.exe', '.')],
    datas=[
        ('third_party/Image-to-FEN-Converter/models/*.pth', 'third_party/Image-to-FEN-Converter/models'),
        ('assets/*', 'assets'),
    ],
    hiddenimports=[
        'numpy', 'cv2', 'mss', 'PIL', 'chess', 'torch', 'torchvision',
        'skimage', 'skimage.measure', 'skimage.morphology',
        'PySide6', 'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets',
    ],
    win_private_assemblies=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ChessBot',
    debug=False,
    strip=False,
    upx=True,
    console=False,
    icon=os.path.join(project_root, 'assets', 'icon_logo.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    name='ChessBot',
)

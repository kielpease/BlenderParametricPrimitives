"""Build this independent Blender add-on with Python's standard library."""
import ast
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'blender_parametric_primitives'


def build():
    source = ROOT / PACKAGE
    tree = ast.parse((source / '__init__.py').read_text(encoding='utf-8-sig'))
    metadata = next(ast.literal_eval(s.value) for s in tree.body if isinstance(s, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == 'bl_info' for t in s.targets))
    version = '.'.join(map(str, metadata['version']))
    target = ROOT / 'dist' / f'{PACKAGE}-{version}.zip'
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(source.rglob('*')):
            if path.suffix not in {'.py', '.md', '.svg'}:
                continue
            text = path.read_text(encoding='utf-8-sig')
            if path.suffix == '.py':
                ast.parse(text, filename=str(path))
            info = ZipInfo(path.relative_to(ROOT).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            archive.writestr(info, text.encode('utf-8'), compress_type=ZIP_DEFLATED, compresslevel=9)
    return target


if __name__ == '__main__':
    print(build())

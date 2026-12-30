"""Build and test an editable Mexico source snapshot entirely on its enrolled USB volume."""
import argparse
import hashlib
from html.parser import HTMLParser
import importlib
import json
import math
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time
import uuid
import zipfile


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def require(test, message):
    if not test:
        raise ValueError(message)


def guard(root, config):
    volume = Path(config['mountPoint'])
    info = plistlib.loads(subprocess.check_output(['rtk', 'proxy', 'diskutil', 'info', '-plist', str(volume)]))
    require(volume.is_mount() and root.is_relative_to(volume) and root.stat().st_dev == volume.stat().st_dev
            and info['VolumeUUID'] == config['volumeUUID'] and info['MountPoint'] == str(volume)
            and info['BusProtocol'] == 'USB' and not info['Internal'] and info['WritableVolume'], '外接卷身份或写入状态不符')


class NodeNames(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names = []

    def handle_starttag(self, tag, attrs):
        name = dict(attrs).get('data-u-name')
        if name:
            self.names.append(name)


def files(directory):
    return sorted(path for path in directory.rglob('*') if path.is_file()
                  and not any(part.startswith('.') or part == '__pycache__' for part in path.relative_to(directory).parts))


def lua_files(author):
    return [path for path in files(author / 'scripts') if path.suffix == '.lua']


def source_signature(root, config):
    author = root / config['author']
    tools = root / 'workspace/tools/gemini_handoff/worlds/mexico'
    signature = []
    for folder in (author, tools):
        for path in files(folder):
            if folder == author and path.relative_to(folder).parts[0] == 'package':
                continue
            stat = path.stat()
            signature.append((str(path), stat.st_size, stat.st_mtime_ns))
    return signature


def snapshot(root, config, run):
    work = run / 'workspace'
    author = root / config['author']
    candidate = work / 'project/ai-sessions' / config['workspaceId'] / 'wprefabs' / config['prefabId']
    relative_tools = Path('tools/gemini_handoff/worlds/mexico')
    tools = work / relative_tools
    for source, destination in [(root / 'workspace' / relative_tools, tools), (author, candidate)]:
        for path in files(source):
            rel = path.relative_to(source)
            if source == author and rel.parts[0] == 'package':
                continue
            out = destination / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out)
    target = work / 'docs/gemini-handoff/lanes/mexico/target.json'
    target.parent.mkdir(parents=True)
    write_json(target, {'projectRoot': str(work / 'project'), 'workspaceId': config['workspaceId'], 'prefabId': config['prefabId']})
    return candidate, tools


def templates(author, tools, generate):
    sys.path.insert(0, str(tools))
    pes = importlib.import_module('install_pes_football_lua')
    ui = importlib.import_module('build_mexico_ui')
    expected = {author / 'scripts' / (name + '.lua'): getattr(pes, name.upper() + '_PES_LUA') for name in
                ('fresh_ai', 'fresh_ball', 'worldcup_npc', 'worldcup_hud', 'worldcup_kingdom', 'worldcup_camera')}
    layouts = {'1920x1080.html': ui.LANDSCAPE_HTML, '1170x2532.html': ui.PORTRAIT_HTML}
    nodes = []
    for filename, html in layouts.items():
        expected[author / 'assets/uis/ui-worldcup-hud/html' / filename] = html
        doc = NodeNames()
        doc.feed(html)
        require(len(doc.names) == len(set(doc.names)), f'布局含重名节点 {filename}')
        nodes.append(set(doc.names))
    require(nodes[0] == nodes[1] and {'dismissSubtitleBtn', 'subtitleModeBtn', 'npcDialogPanel'} <= nodes[0], '双端节点不一致')
    for path, value in expected.items():
        data = value.encode()
        if generate:
            path.write_bytes(data)
        require(path.read_bytes() == data, f'生成器与作者文件不一致 {path.name}')
    return {'synced': [str(p.relative_to(author)) for p in expected], 'layoutNodes': len(nodes[0])}


def regress(author, tools, run):
    from lupa import LuaRuntime
    lua = LuaRuntime()
    for path in lua_files(author):
        lua.compile(path.read_bytes(), name=path.name)
    import unittest
    modules = [importlib.import_module(p.stem) for p in sorted(tools.glob('test*offline.py'))]
    npc = importlib.import_module('test_mobile_npc_offline')
    require(npc.PREFAB_PATH == author, 'NPC 读取了其他作者根')
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in modules)
    with (run / 'unittest.txt').open('w', encoding='utf-8') as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    require(result.wasSuccessful() and result.testsRun >= 36 and not result.skipped, '离线方法失败或缺项')
    cases = json.loads((run / 'switches.json').read_text())['passed']
    require(len({tuple(row) for row in cases}) == 900, '切人矩阵缺项')
    return {'methods': result.testsRun, 'switchCases': len(cases), 'luaCompiled': len(list(lua_files(author)))}


def pack(author, tools, run):
    entries = {prefix + '/' + str(p.relative_to(folder)): p for prefix, folder in [('worldcup-mexico', author), ('mexico-tools', tools)] for p in files(folder)}
    hashes = {k: digest(p) for k, p in sorted(entries.items())}
    output = run / 'worldcup-mexico-source.zip'
    with zipfile.ZipFile(output, 'x') as package:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            with package.open(info, 'w') as out, entries[name].open('rb') as source:
                shutil.copyfileobj(source, out, length=1 << 20)
    with output.open('rb+') as data:
        os.fsync(data.fileno())
    with zipfile.ZipFile(output) as package:
        require(set(package.namelist()) == set(hashes), '封装文件清单变化')
        for name, expected in hashes.items():
            with package.open(name) as data:
                require(hashlib.file_digest(data, 'sha256').hexdigest() == expected, f'回读失败 {name}')
    write_json(run / 'sha256-files.json', hashes)
    return output, hashes


def check_official(root, config, author, hashes):
    release = root / 'releases' / config['revision']
    official = release / 'worldcup-mexico-editable.wprefab'
    with zipfile.ZipFile(release / 'source-baseline.zip') as archive:
        source_hashes = {name: value for name, value in hashes.items() if name.startswith('worldcup-mexico/')}
        names = {n for n in archive.namelist() if n.startswith('worldcup-mexico/') and n.split('/')[1] != 'package' and not any(part.startswith('.') for part in Path(n).parts)}
        require(names == set(source_hashes), '当前作者目录与正式版本的文件清单有差异')
        for name, value in source_hashes.items():
            with archive.open(name) as data:
                require(hashlib.file_digest(data, 'sha256').hexdigest() == value, f'正式版本来源已有变化 {name}')
    require(digest(official) == config['officialPackageSHA256'], '官方导出哈希不同')
    with zipfile.ZipFile(official) as package:
        require(package.testzip() is None, '正式包 CRC 校验失败')
        scripts = json.loads(package.read('SerializePcgData.json'))['runtimeScripts'].values()
        require(all(s.get('referenceName') or (s.get('isModuleScript') and s.get('referencePath')) for s in scripts), '嵌入脚本缺少来源')
        embedded = {s['referenceName']: s['content'].encode() for s in scripts if s.get('referenceName')}
        for path in lua_files(author):
            require(embedded[path.name] == path.read_bytes(), f'正式导出内脚本与外接源码不同 {path.name}')
    return {'revision': config['revision'], 'sha256': digest(official), 'path': str(official)}


def regenerate_stadium(author, tools, run, config):
    models = author / 'assets/models'
    pitch = models / 'model-mexico-pitch/topology/model.glb'
    terrace = models / 'model-mex-tribuna-sol/topology/model.glb'
    output = run / 'stadium-models'
    subprocess.run(['rtk', 'proxy', config['visualPython'], '-B', str(tools / 'build_sol_terrace.py'),
                    str(pitch), str(output)], check=True)
    results = {}
    for generated, destination in [(output / 'pitch.glb', pitch), (output / 'tribuna.glb', terrace)]:
        shutil.copyfile(generated, destination)
        results[destination.parent.parent.name] = digest(destination)
    return results


def regenerate_barrios(author, tools, run, config):
    output = run / 'barrios-models'
    subprocess.run(['rtk', 'proxy', config['visualPython'], '-B', str(tools / 'build_mexico_barrios.py'),
                    str(author / 'prefab.json'), str(output)], check=True)
    models = author / 'assets/models'
    generated = {p.stem: digest(p) for p in output.glob('*.glb') if not p.name.startswith('.')}
    for name, expected in generated.items():
        require(digest(models / ('model-mex-barrios-' + name) / 'topology/model.glb') == expected,
                f'街区模型与生成源有差异 {name}')
    placements = json.loads((output / 'layout.json').read_text())
    nodes = json.loads((author / 'prefab.json').read_text())['nodeTransformDatas']
    by_id = {node['id']: node['basic'] for node in nodes}
    placed = {node['basic']['nodeName']: node for node in nodes if node['basic']['nodeName'].startswith('barrio-')}
    require(len(placements) == len(placed), '街区节点清单变化')
    for row in placements:
        placed_node = placed[row['name']]
        node = placed_node['basic']
        require(placed_node['physics']['physicsColliderData']['enableCollision'] == row['collision'],
                f"街区碰撞与布置有差异 {row['name']}")
        parent = by_id[node['parentId']]
        rotation = parent['rot']
        require(abs(rotation['x']) + abs(rotation['z']) < .00001, '街区挂点应保持竖直')
        yaw = 2 * math.atan2(rotation['y'], rotation['w'])
        dx, dz = row['x'] * parent['scale']['x'], row['z'] * parent['scale']['z']
        expected = {'x': parent['pos']['x'] + dx*math.cos(yaw) + dz*math.sin(yaw),
                    'y': parent['pos']['y'] + row['y']*parent['scale']['y'],
                    'z': parent['pos']['z'] + dz*math.cos(yaw) - dx*math.sin(yaw)}
        require(parent['nodeName'] == row['parent'] and all(abs(node['pos'][k]-expected[k]) < .001 for k in 'xyz'),
                f"街区挂点或局部位置有差异 {row['name']}")
    return {'models': generated, 'placements': len(placements)}


def build(root, generate, official):
    config = json.loads((root / 'workspace.json').read_text())
    guard(root, config)
    run = root / 'runs' / uuid.uuid4().hex
    run.mkdir()
    try:
        for key in list(os.environ):
            if key.startswith('MEXICO_') and 'SOURCE' in key:
                del os.environ[key]
        os.environ['MEXICO_MATRIX_OUT'] = str(run / 'switches.json')
        os.environ['TMPDIR'] = str(run / 'tmp')
        (run / 'tmp').mkdir()
        before = source_signature(root, config)
        author, tools = snapshot(root, config, run)
        require(source_signature(root, config) == before, '复制期间源码已变化，本次快照作废')
        report = {'volumeUUID': config['volumeUUID'], 'run': str(run), 'source': str(root / config['author']), 'testedSnapshot': str(author)}
        report.update(templates(author, tools, generate))
        if generate and (tools / 'build_sol_terrace.py').is_file():
            report['generatedModelSHA256'] = regenerate_stadium(author, tools, run, config)
        if generate and (author / 'assets/models/model-mex-barrios-calzadas').is_dir():
            report['barrios'] = regenerate_barrios(author, tools, run, config)
        report.update(regress(author, tools, run))
        package, hashes = pack(author, tools, run)
        report.update({'sourcePackage': str(package), 'sha256': digest(package), 'entriesReadBack': len(hashes)})
        if official:
            report['official'] = check_official(root, config, author, hashes)
        guard(root, config)
        write_json(run / 'result.json', dict(report, success=True))
    except Exception as exc:
        write_json(run / 'failure.json', {'exception': str(exc)})
        raise
    print(run / 'result.json', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--generate', action='store_true', help='Regenerate gameplay, both layouts and the stadium models in the snapshot')
    parser.add_argument('--check-official', action='store_true', help='Also require exact parity with the enrolled official export')
    parser.add_argument('--watch', action='store_true', help='Build now and rebuild on source edits in the foreground')
    parser.add_argument('--max-builds', type=int, default=0, help='Maximum watch iterations, zero for unlimited')
    args = parser.parse_args()
    root = args.root.resolve()
    if not args.watch:
        build(root, args.generate, args.check_official)
    else:
        config = json.loads((root / 'workspace.json').read_text())
        previous = None
        builds = 0
        while True:
            guard(root, config)
            current = source_signature(root, config)
            if current != previous:
                command = ['rtk', 'proxy', sys.executable, '-B', __file__, '--root', str(root)]
                if args.generate:
                    command.append('--generate')
                if args.check_official:
                    command.append('--check-official')
                last = subprocess.run(command)
                previous = current
                builds += 1
                if args.max_builds and builds >= args.max_builds:
                    sys.exit(last.returncode)
            time.sleep(3)

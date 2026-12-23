"""Pack the generator's pinned converter output using the local bridge parser."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'custom_components/lightlayer'))
from light_library import pack, read_catalog

if __name__ == '__main__':
    source = json.load(sys.stdin)
    catalog = pack(source['lights'], source['version'])
    path = Path(sys.argv[1])
    path.write_text(json.dumps(catalog, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
    read_catalog(path)
    print(len(catalog['models']), 'light profiles,', len(catalog['groups']), 'feature sets')

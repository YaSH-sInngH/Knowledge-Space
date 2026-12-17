"""Check lesson/file equality and structure; optionally execute saved examples."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='execute all selected saved examples')
    parser.add_argument('--prefix', default='', help='unit prefix, for example 5.4 or 5.4.1')
    args = parser.parse_args()
    readme = (ROOT/'README.md').read_text()
    pages = [p for section in ('5.3', '5.4', '5.5', '5.6', '5.7', '5.10', '5.11', '5.12')
             for p in ROOT.glob(f'QA-{section}.*.md')]
    pages.sort(key=lambda p: tuple(map(int, p.name.split('-')[1].split('.'))))
    pages = [p for p in pages if not args.prefix or p.name.split('-')[1] == args.prefix
             or p.name.split('-')[1].startswith(args.prefix+'.')]
    if not pages:
        raise SystemExit('No matching lesson pages')
    examples = 0
    for page in pages:
        unit = page.name.split('-')[1]
        text = page.read_text()
        assert text.count('## Sources') == 1, page.name
        assert re.search(r'Verified on: \d{4}-\d{2}-\d{2}\s*$', text), page.name
        assert len(re.findall(r'^```', text, re.M)) % 2 == 0, page.name
        headings = re.findall(r'^## (.+)', text, re.M)
        assert headings[-1] == 'Sources', page.name
        for i, heading in enumerate(headings[:-1], 1):
            assert heading.startswith(f'{unit}.{i} '), (page.name, heading)
        for block in re.findall(r'```text\n(.*?)```', text, re.S):
            for line in block.splitlines():
                assert line.isascii() and len(line) < 65, (page.name, line)
        anchor = 'topic-'+unit.replace('.', '-')
        title = re.search(r'^# '+re.escape(unit)+r' (.+)$', text, re.M)[1]
        assert f'[{title}]({page.name}#{anchor})' in readme, page.name
        for destination in re.findall(r'\]\(([^)]+)\)', text):
            if destination.startswith(('http://', 'https://')):
                continue
            filename, _, fragment = destination.partition('#')
            target = ROOT/filename if filename else page
            assert target.exists(), (page.name, destination)
            if fragment:
                assert f'id="{fragment}"' in target.read_text(), (page.name, destination)
        for name, source in re.findall(r'```python file=([^\n]+)\n(.*?)```', text, re.S):
            saved = ROOT/'code'/unit/name
            assert saved.read_text() == source, (page.name, 'inline/file mismatch', name)
            assert f'](code/{unit}/{name})' in text, (page.name, 'missing runnable link')
            compile(source, str(saved), 'exec')
            examples += 1
            if args.run:
                result = subprocess.run([sys.executable, '-B', str(saved)], cwd=ROOT,
                                        capture_output=True, text=True, timeout=60)
                assert result.returncode == 0, (name, result.stdout, result.stderr)
                print('PASS', unit, name, result.stdout.strip(), flush=True)
    print(f'{len(pages)} pages; {examples} matching runnable files; structure checks passed.')


if __name__ == '__main__':
    main()

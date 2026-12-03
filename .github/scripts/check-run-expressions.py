import glob
import sys

import yaml

files = sorted(glob.glob(".github/workflows/*.y*ml") + glob.glob(".github/actions/**/action.y*ml", recursive=True))
found = False


def walk(node, path):
    global found
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            if key.value == "run" and isinstance(value, yaml.ScalarNode) and "${{" in value.value:
                line = value.start_mark.line + 1
                print(f"::error file={path},line={line}::Pass expressions to this run step through env: and use \"$VAR\" in the script")
                found = True
            walk(value, path)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            walk(item, path)


for path in files:
    with open(path) as f:
        walk(yaml.compose(f), path)

sys.exit(1 if found else 0)

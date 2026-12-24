#!/usr/bin/env python3

import fnmatch
import yaml
import os
import sys

# Default repository mapping for known clients
DEFAULT_REPOS = {
    'besu': 'besu-eth/besu',
    'caplin': 'erigontech/erigon',
    'erigon': 'erigontech/erigon',
    'ethlambda': 'lambdaclass/ethlambda',
    'ethrex': 'lambdaclass/ethrex',
    'geth': 'ethereum/go-ethereum',
    'lighthouse': 'sigp/lighthouse',
    'vibehouse': 'dapplion/vibehouse',
    'nimbus-eth2': 'status-im/nimbus-eth2',
    'nimbus-validator-client': 'status-im/nimbus-eth2',
    'nimbus-eth1': 'status-im/nimbus-eth1',
    'prysm-beacon-chain': 'offchainlabs/prysm',
    'prysm-validator': 'offchainlabs/prysm',
    'teku': 'consensys-incorporated/teku',
    'lodestar': 'chainsafe/lodestar',
    'reth': 'paradigmxyz/reth',
    'silver': 'gattaca-com/silver',
    'leanvm-sidecar': 'leanEthereum/leanVM',
    'nethermind': 'nethermindeth/nethermind',
    'eleel': 'sigp/eleel',
    'dummy-el': 'ethpandaops/dummy-el',
    'grandine': 'grandinetech/grandine',
    'flashbots-builder': 'flashbots/builder',
    'tx-fuzz': 'MariusVanDerWijden/tx-fuzz',
    'ethereum-genesis-generator': 'ethpandaops/ethereum-genesis-generator',
    'mev-rs': 'ralexstokes/mev-rs',
    'reth-rbuilder': 'flashbots/rbuilder',
    'rustic-builder': 'pawanjay176/rustic-builder',
    'mev-boost': 'flashbots/mev-boost',
    'mev-boost-relay': 'flashbots/mev-boost-relay',
    'goevmlab': 'holiman/goevmlab',
    'eth-das-guardian': 'probe-lab/eth-das-guardian',
    'syncoor': 'ethpandaops/syncoor',
    'zeam': 'blockblaz/zeam',
    'ream': 'ReamLabs/ream',
    'consensoor': 'ethpandaops/consensoor',
    'meth': 'ethereum/go-ethereum',
    'nevermind': 'nethermindeth/nethermind',
    'ere-server-zisk': 'eth-act/ere',
    'zkboost': 'eth-act/zkboost',
    'fuzztools': 'protocol-security/fuzztools',
    'trueblocks': 'TrueBlocks/trueblocks-core',
    # Add more defaults as needed
}

# Build argument defaults for special cases
BUILD_ARGS = {
    'mev-rs/main-minimal': 'FEATURES=minimal-preset',
    'reth-rbuilder/develop': 'RBUILDER_BIN=reth-rbuilder'
}

# Clients that need to have minimal builds created automatically
MINIMAL_VARIANTS = [
    'grandine',
    'mev-rs',
    'prysm-beacon-chain',
    'prysm-validator',
    'nimbus-eth2',
    'nimbus-validator-client',
    'silver'
]

# Clients that need to have sentry builds created automatically
SENTRY_VARIANTS = [
    'lighthouse',
    'nimbus-eth2'
]

NIMBUS_KINDS = {
    'nimbus-eth2': 'beacon',
    'nimbus-validator-client': 'validator'
}

# Clients that need to have xatu sidecar builds created automatically
SIDECAR_VARIANTS = []

def flatten_groups(raw_config):
    """Flatten the grouped branches.yaml structure into a flat client dict.

    Top-level keys are groups (el, cl, mev, zk, tooling, other, lean). Each group
    may declare `common_branches:` which are merged into every client's branches
    under its `clients:` map. A client can set `skip_common: true` to opt out, or
    `common_repository:` to build the common branches matching `common_branches_match:`
    (a glob or list of globs, default `*`) from another repository; the rest build from the client's
    own repository.
    """
    flat = {}
    for group_name, group_data in raw_config.items():
        if not isinstance(group_data, dict):
            continue
        common_branches = group_data.get('common_branches', []) or []
        clients = group_data.get('clients', {}) or {}
        for client_name, client_config in clients.items():
            merged = dict(client_config) if client_config else {}
            skip_common = merged.pop('skip_common', False)
            common_repository = merged.pop('common_repository', None)
            common_match = merged.pop('common_branches_match', '*')
            if isinstance(common_match, str):
                common_match = [common_match]
            if common_branches and not skip_common and common_repository:
                custom = list(merged.get('custom_configs', []) or [])
                tags = {c['tag'] for c in custom}
                existing = list(merged.get('branches', []) or [])
                for cb in common_branches:
                    if cb in tags:
                        continue
                    if any(fnmatch.fnmatch(cb, m) for m in common_match):
                        custom.append({'name': cb, 'repository': common_repository, 'ref': cb, 'tag': cb})
                    elif cb not in existing:
                        existing.append(cb)
                merged['custom_configs'] = custom
                merged['branches'] = existing
            elif common_branches and not skip_common:
                existing = list(merged.get('branches', []) or [])
                for cb in common_branches:
                    if cb not in existing:
                        existing.append(cb)
                merged['branches'] = existing
            flat[client_name] = merged
    return flat


def generate_config():
    # Read the simplified branches configuration
    with open('branches.yaml', 'r') as f:
        raw_config = yaml.safe_load(f)

    # Flatten grouped structure (el/cl/mev/...) into a per-client dict,
    # merging each group's `common_branches:` into its clients.
    branches_config = flatten_groups(raw_config)

    sidecar_config = branches_config.setdefault('leanvm-sidecar', {})
    devnet_revisions = sidecar_config.pop('devnets', None) or {}
    sidecar_branches = sidecar_config.setdefault('branches', [])
    for revision in devnet_revisions.values():
        if revision not in sidecar_branches:
            sidecar_branches.append(revision)

    # Expand combined client definitions
    expanded_config = {}
    for client_name, client_config in branches_config.items():
        if client_name == 'prysm':
            # Expand prysm into both beacon and validator
            expanded_config['prysm-beacon-chain'] = client_config
            expanded_config['prysm-validator'] = client_config
        elif client_name == 'nimbus':
            # Expand nimbus into both eth2 and validator
            validator_client_config = dict(client_config)
            skipped = validator_client_config.pop('skip_validator_client', None) or []
            validator_client_config['branches'] = [
                b for b in validator_client_config.get('branches', []) if b not in skipped
            ]
            expanded_config['nimbus-eth2'] = {k: v for k, v in client_config.items() if k != 'skip_validator_client'}
            expanded_config['nimbus-validator-client'] = validator_client_config
        else:
            # Keep as-is
            expanded_config[client_name] = client_config

    branches_config = expanded_config

    # Output configuration list
    config_list = []

    # Process each client
    for client_name, client_config in branches_config.items():
        # Skip commented out clients
        if client_name.startswith('#'):
            continue

        # Get default repository for this client
        default_repo = DEFAULT_REPOS.get(client_name, f"ethpandaops/{client_name}")

        skip_minimal = set(client_config.get('skip_minimal', []) or [])

        # Process main branches
        if 'branches' in client_config:
            for branch_spec in client_config['branches']:
                # Check if this is a branch with a tag override (e.g. "prototype/focil:focil")
                if ':' in branch_spec:
                    branch, special_tag = branch_spec.split(':', 1)
                    process_branch(client_name, default_repo, branch, special_tag, config_list)
                else:
                    # Regular branch
                    # Replace any slashes in branch name with hyphens for the tag
                    safe_branch_name = branch_spec.replace('/', '-')
                    process_branch(client_name, default_repo, branch_spec, safe_branch_name, config_list)

                    # Auto-generate minimal builds if needed
                    if client_name in MINIMAL_VARIANTS and branch_spec not in skip_minimal:
                        process_branch(client_name, default_repo, branch_spec, f"{safe_branch_name}-minimal", config_list)

                    # Auto-generate sentry builds if needed
                    if client_name in SENTRY_VARIANTS:
                        if branch_spec == 'stable':
                            process_branch(client_name, default_repo, branch_spec, "xatu-sentry", config_list)
                        elif branch_spec == 'unstable':
                            process_branch(client_name, default_repo, branch_spec, "xatu-sentry-unstable", config_list)

                    # Auto-generate xatu sidecar builds if needed
                    if client_name in SIDECAR_VARIANTS:
                        # No devnet variants: temu only ships patches/consensys/teku/master.patch
                        if branch_spec == 'unstable':
                            process_branch(client_name, default_repo, branch_spec, "xatu-sidecar-unstable", config_list)
                        # Teku uses master as its main development branch (equivalent to unstable)
                        elif client_name == 'teku' and branch_spec == 'master':
                            process_branch(client_name, default_repo, branch_spec, "xatu-sidecar-master", config_list)

        # Process alternate repositories if they exist
        if 'alt_repos' in client_config:
            for alt_repo, branches in client_config['alt_repos'].items():
                # Extract the first part of the repo name for the tag prefix
                repo_parts = alt_repo.split('/')
                prefix = repo_parts[0].lower()

                for branch_spec in branches:
                    # Check if this is a branch with a tag override (e.g. "prototype/focil:focil")
                    if ':' in branch_spec:
                        branch, special_tag = branch_spec.split(':', 1)
                        # Create the target tag with prefix and special tag
                        target_tag = f"{prefix}-{special_tag}"
                        process_branch(client_name, alt_repo, branch, target_tag, config_list)
                    else:
                        # Regular branch with prefix
                        # Replace any slashes in branch name with hyphens for the tag
                        safe_branch_name = branch_spec.replace('/', '-')
                        target_tag = f"{prefix}-{safe_branch_name}"
                        process_branch(client_name, alt_repo, branch_spec, target_tag, config_list)

                        # Auto-generate minimal builds for alt repos too
                        if client_name in MINIMAL_VARIANTS and branch_spec not in skip_minimal:
                            process_branch(client_name, alt_repo, branch_spec, f"{prefix}-{safe_branch_name}-minimal", config_list)

        # Process custom configurations if they exist
        if 'custom_configs' in client_config:
            custom_tags = {c['tag'] for c in client_config['custom_configs']}
            for custom_config in client_config['custom_configs']:
                # Extract required fields
                name = custom_config['name']
                ref = custom_config['ref']
                tag = custom_config['tag']
                
                # Optional source_patch field
                source_patch = custom_config.get('source_patch')
                
                repository = custom_config.get('repository', default_repo)

                config_list[:] = [
                    c for c in config_list
                    if not (c['target']['repository'] == f'ethpandaops/{client_name}' and c['target']['tag'] == tag)
                ]
                process_branch_custom(client_name, repository, ref, tag, config_list, source_patch)

                minimal_tag = f"{tag}-minimal"
                if (client_name in MINIMAL_VARIANTS and not tag.endswith('-minimal')
                        and minimal_tag not in custom_tags and tag not in skip_minimal):
                    config_list[:] = [
                        c for c in config_list
                        if not (c['target']['repository'] == f'ethpandaops/{client_name}' and c['target']['tag'] == minimal_tag)
                    ]
                    process_branch_custom(client_name, repository, ref, minimal_tag, config_list, source_patch)

    # Sort configs by client name for better readability
    config_list.sort(key=lambda x: extract_client_name(x))

    # Group items by client name
    client_groups = {}
    for config in config_list:
        client_name = extract_client_name(config)
        if client_name not in client_groups:
            client_groups[client_name] = []
        client_groups[client_name].append(config)

    # Write the generated config to config.yaml with fancy headers
    with open('config.yaml', 'w') as f:
        f.write('# AUTOMATICALLY GENERATED - DO NOT EDIT DIRECTLY\n')
        f.write('# Edit branches.yaml and run generate_config.py instead\n\n')

        first_client = True
        for client_name, configs in client_groups.items():
            if not first_client:
                f.write('\n')  # Add extra space between client sections
            else:
                first_client = False

            # Create fancy header with client name
            header = f"{'#' * (len(client_name) + 8)}\n"  # Top row of #
            header += f"# {client_name} #\n"              # Client name with # on sides
            header += f"{'#' * (len(client_name) + 8)}"   # Bottom row of #
            f.write(header + '\n')

            # Dump the configs for this client
            for config in configs:
                f.write('- ')
                yaml_str = yaml.dump(config, default_flow_style=False)
                # Indent all lines except the first
                indented_yaml = yaml_str.replace('\n', '\n  ').rstrip()
                f.write(indented_yaml + '\n')

    print(f"Generated config.yaml with {len(config_list)} configurations")

def extract_client_name(config):
    """Extract the client name from a config"""
    return config['target']['repository'].split('/')[1]

def longest_prefix_dockerfile(base, target_tag, sep='-'):
    """Return `<base><sep><suffix>` for the longest suffix that equals the tag or prefixes it at a `-`."""
    if not target_tag:
        return None
    tag = target_tag.removesuffix('-minimal')
    directory, name = os.path.split(base)
    best = None
    for entry in os.listdir(directory):
        if not entry.startswith(name + sep) or entry.endswith('.dockerignore'):
            continue
        suffix = entry[len(name) + len(sep):]
        if suffix == 'minimal':
            continue
        if (tag == suffix or tag.startswith(suffix + '-')) and (best is None or len(suffix) > len(best)):
            best = suffix
    return f"{base}{sep}{best}" if best else None

def get_nimbus_tagged_dockerfile(client_name, target_tag):
    base = f"./nimbus-eth2/Dockerfile.{NIMBUS_KINDS[client_name]}"
    tagged_path = longest_prefix_dockerfile(base, target_tag)
    # orb devnets need the PQ toolchain; keep in sync with build-push-nimbus-eth2.yml
    if not tagged_path and target_tag and target_tag.startswith('orb-'):
        tagged_path = longest_prefix_dockerfile(base, 'pq')
    return tagged_path

def get_dockerfile_path(client_name, target_tag=None):
    """Determine the dockerfile path based on client name and tag conventions"""
    # Special cases for different clients
    if client_name == 'reth-rbuilder':
        return f"./{client_name}/Dockerfile.rbuilder"
    elif client_name in NIMBUS_KINDS:
        tagged_path = get_nimbus_tagged_dockerfile(client_name, target_tag)
        if tagged_path:
            return tagged_path
        kind = NIMBUS_KINDS[client_name]
        if target_tag and 'minimal' in target_tag:
            return f"./nimbus-eth2/Dockerfile.{kind}-minimal"
        return f"./nimbus-eth2/Dockerfile.{kind}"
    elif client_name == 'prysm-beacon-chain':
        return longest_prefix_dockerfile("./prysm/Dockerfile.beacon", target_tag) or "./prysm/Dockerfile.beacon"
    elif client_name == 'silver':
        return longest_prefix_dockerfile("./silver/Dockerfile", target_tag, sep='.') or "./silver/Dockerfile.main"
    elif client_name == 'prysm-validator':
        return f"./prysm/Dockerfile.validator"
    elif client_name == 'grandine':
        if target_tag and os.path.exists(f"./{client_name}/Dockerfile.{target_tag}"):
            return f"./{client_name}/Dockerfile.{target_tag}"
        if target_tag and 'minimal' in target_tag:
            return f"./{client_name}/Dockerfile.minimal"
        return f"./{client_name}/Dockerfile"

    # Prefer a per-tag Dockerfile if one is shipped alongside the default
    # (e.g. ./lighthouse/Dockerfile.eth-act-optional-proofs)
    if target_tag:
        tagged_path = f"./{client_name}/Dockerfile.{target_tag}"
        if os.path.exists(tagged_path):
            return tagged_path

    # Base path is usually the client directory with a Dockerfile
    default_path = f"./{client_name}/Dockerfile"

    # Check if the directory and file exists
    if os.path.exists(default_path):
        return default_path

    return None

def get_build_script(client_name, branch, target_tag=None):
    """Determine the build script path based on client name and tag conventions"""
    # Standard build script location
    standard_script = f"./{client_name}/build.sh"

    # Special cases for different clients
    if client_name == 'lighthouse' and target_tag and 'xatu-sentry' in target_tag:
        return f"./{client_name}/xatu-sentry.sh"
    elif client_name == 'nimbus-eth2' and target_tag and 'xatu-sentry' in target_tag:
        return f"./{client_name}/xatu-sentry.sh"
    elif client_name == 'lighthouse' and target_tag and 'xatu-sidecar' in target_tag:
        return f"./{client_name}/xatu-sidecar.sh"
    elif client_name == 'teku' and target_tag and 'xatu-sidecar' in target_tag:
        return f"./{client_name}/xatu-sidecar.sh"
    elif client_name == 'besu':
        return "./besu/build.sh"
    elif client_name == 'lodestar':
        return f"./{client_name}/build.sh"
    elif client_name == 'prysm-beacon-chain':
        if target_tag and 'minimal' in target_tag:
            return f"./prysm/build_beacon_minimal.sh"
        return f"./prysm/build_beacon.sh"
    elif client_name == 'prysm-validator':
        if target_tag and 'minimal' in target_tag:
            return f"./prysm/build_validator_minimal.sh"
        return f"./prysm/build_validator.sh"
    elif client_name == 'grandine':
        return f"./{client_name}/build.sh"

    # Check if the standard script exists
    if os.path.exists(standard_script):
        return standard_script

    return None

def get_build_args_script(client_name, branch, target_tag=None):
    """Determine the script that resolves build args from the source at build time"""
    # nimbus pins the Nim versions it accepts in its config.nims and fails
    # the build on anything else, so the base image tag is resolved per ref
    if client_name in ('nimbus-eth2', 'nimbus-validator-client'):
        return './nimbus-eth2/nim-version.sh ./leanvm-sidecar/revision.sh'
    if client_name == 'nimbus-eth1':
        return './nimbus-eth2/nim-version.sh'

    dockerfile_path = get_dockerfile_path(client_name, target_tag)
    if dockerfile_path and uses_leanvm_sidecar(dockerfile_path):
        return './leanvm-sidecar/revision.sh'

    return None

def uses_leanvm_sidecar(dockerfile_path):
    with open(dockerfile_path, 'r') as f:
        return any(line.startswith('ARG LEANVM_REV') for line in f)

def get_source_submodules(client_name):
    """Determine whether the source checkout needs its submodules"""
    # nimbus's Makefile clones dozens of submodules on its own when they are missing,
    # anonymously from inside docker, which GitHub rejects once several builds share an IP
    if client_name in ('nimbus-eth1', 'nimbus-eth2', 'nimbus-validator-client'):
        return 'recursive'

    return None

def get_build_args(client_name, source_repo, branch, target_tag):
    """Determine the build arguments based on conventions"""
    # Check for known build args based on client/repo/tag combinations
    key_full = f"{source_repo}/{target_tag}"
    key_repo_branch = f"{source_repo}/{branch}"
    key_client_tag = f"{client_name}/{target_tag}"

    if key_full in BUILD_ARGS:
        return BUILD_ARGS[key_full]
    elif key_repo_branch in BUILD_ARGS:
        return BUILD_ARGS[key_repo_branch]
    elif key_client_tag in BUILD_ARGS:
        return BUILD_ARGS[key_client_tag]

    # Special cases
    if client_name in NIMBUS_KINDS and get_nimbus_tagged_dockerfile(client_name, target_tag):
        return 'PRESET=minimal' if target_tag.endswith('-minimal') else None
    elif client_name == 'mev-rs' and 'minimal' in target_tag:
        return 'FEATURES=minimal-preset'
    elif client_name == 'silver' and target_tag.endswith('-minimal'):
        return 'PRESET=minimal'
    elif client_name == 'reth-rbuilder':
        return 'RBUILDER_BIN=reth-rbuilder'

    return None

def process_branch(client_name, source_repo, branch, target_tag, config_list):
    """Process a single branch configuration"""
    # Create the basic configuration
    config = {
        'source': {
            'repository': source_repo,
            'ref': branch
        },
        'target': {
            'tag': target_tag,
            'repository': f'ethpandaops/{client_name}'
        }
    }

    source_submodules = get_source_submodules(client_name)
    if source_submodules:
        config['source']['submodules'] = source_submodules

    # Add dockerfile if one exists for this client
    dockerfile_path = get_dockerfile_path(client_name, target_tag)
    if dockerfile_path:
        config['target']['dockerfile'] = dockerfile_path

    # Add build script if one exists for this client/branch combination
    build_script = get_build_script(client_name, branch, target_tag)
    if build_script:
        config['build_script'] = build_script

    # Add build args if needed
    build_args = get_build_args(client_name, source_repo, branch, target_tag)
    if build_args:
        config['build_args'] = build_args

    # Add a build args script if one applies to this client
    build_args_script = get_build_args_script(client_name, branch, target_tag)
    if build_args_script:
        config['build_args_script'] = build_args_script

    config_list.append(config)

def process_branch_custom(client_name, source_repo, branch, target_tag, config_list, source_patch=None):
    """Process a single custom branch configuration with optional patch"""
    # Create the basic configuration
    config = {
        'source': {
            'repository': source_repo,
            'ref': branch
        },
        'target': {
            'tag': target_tag,
            'repository': f'ethpandaops/{client_name}'
        }
    }
    
    # Add source patch if specified
    if source_patch:
        config['source']['patch'] = source_patch
    
    source_submodules = get_source_submodules(client_name)
    if source_submodules:
        config['source']['submodules'] = source_submodules

    # Add dockerfile if one exists for this client
    dockerfile_path = get_dockerfile_path(client_name, target_tag)
    if dockerfile_path:
        config['target']['dockerfile'] = dockerfile_path
    # Add build script if one exists for this client/branch combination
    build_script = get_build_script(client_name, branch, target_tag)
    if build_script:
        config['build_script'] = build_script
    # Add build args if needed
    build_args = get_build_args(client_name, source_repo, branch, target_tag)
    if build_args:
        config['build_args'] = build_args

    # Add a build args script if one applies to this client
    build_args_script = get_build_args_script(client_name, branch, target_tag)
    if build_args_script:
        config['build_args_script'] = build_args_script
    config_list.append(config)

if __name__ == '__main__':
    if not os.path.exists('branches.yaml'):
        print("Error: branches.yaml not found. Please create it first.")
        sys.exit(1)

    generate_config()

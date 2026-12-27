#!/bin/sh
# Rebuild everything the surveys (data/facades/*.json) changed:   sh tools/facades_build.sh [zone] [--force]
# Zones and the old generators run in parallel (max 4); Blender only when a "landmark:<id>" suppression changed.
# Then: ground / vegetation / minimap patches, game/world/village.json, merged colliders.
cd "$(dirname "$0")/.." || exit 1
exec sh tools/lock.sh facades .venv/bin/python tools/facades_build.py "$@"

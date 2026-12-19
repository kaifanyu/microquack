#!/usr/bin/env bash
exec bash "$(dirname "${BASH_SOURCE[0]}")/../agent/claude/train_queue.sh" "$@"

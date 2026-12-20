#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# TEST ONLY. Installed as pr-live in a network-disabled SDK fixture.
set -eu
cd /run/sdk

# The fixture is selected by the test harness, never by MCP arguments.
# Preserve every byte of the server-generated planner line.
cat - response.bin | ./bazel-bin/exchange/offline

#!/bin/sh
# Builds the host test programs from the firmware sources.
set -e
cd "$(dirname "$0")"
# MAYHEM: the patched portapack-mayhem checkout (default: ../mayhem next to this folder)
F="${MAYHEM:-../mayhem}/firmware"
CXX="g++ -O2 -std=c++17 -Wall -I$F/baseband -I$F/common -I$F/application"
$CXX harness.cpp $F/application/meshcore.cpp $F/application/mesh_crypto.cpp -o harness
$CXX tx_test.cpp $F/application/meshcore.cpp $F/application/mesh_crypto.cpp -o tx_test
$CXX advert_test.cpp $F/application/meshcore.cpp $F/application/mesh_crypto.cpp -o advert_test
$CXX crypto_test.cpp $F/application/mesh_crypto.cpp -o crypto_test
$CXX relay_test.cpp $F/application/meshcore.cpp $F/application/mesh_crypto.cpp -o relay_test
echo built: harness tx_test advert_test crypto_test relay_test

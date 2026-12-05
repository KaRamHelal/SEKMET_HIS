#!/bin/bash

set -e
cd /opt/

if [ -z "$1" ]; then
    echo "Please provide a version for emscripten"
    exit -1
fi

mkdir -p /opt/emsdk
cp -a /opt/emsdk-source/. /opt/emsdk/
/opt/emsdk/emsdk install $1
/opt/emsdk/emsdk activate $1

#!/bin/bash
# Compila o inspetor para Java 8 (JVM do LC) e gera lc-inspetor.jar. Requer JDK 9+ no PATH.
set -e
cd "$(dirname "$0")"
rm -rf build && mkdir -p build/classes
javac --release 8 -Xlint:-options -d build/classes src/lcinspetor/Agente.java
printf 'Premain-Class: lcinspetor.Agente\nAgent-Class: lcinspetor.Agente\n' > build/MANIFEST.MF
jar cfm lc-inspetor.jar build/MANIFEST.MF -C build/classes .
rm -rf build
echo "ok: $(pwd)/lc-inspetor.jar"

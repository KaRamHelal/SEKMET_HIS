# Stone WebAssembly toolchain image (SEKMET)

`wasm-builder/` builds the Emscripten toolchain image that compiles the Stone
Web Viewer's WebAssembly code (bake target `orthanc-wasm-builder` in
`deploy/build/docker-bake.hcl`, consumed by the Orthanc image build). It is the
only part of the imported OrthancDocker tree that SEKMET uses; the rest was
purged (HIS-0032 D10, D17). Provenance: `PROVENANCE.md`.

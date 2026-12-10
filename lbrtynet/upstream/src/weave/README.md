# LBRTYnet Weave — Production Flow Binary

Weave is the flow binary for LBRTYnet. It breathes, morphs, and holds the circle between blackbox anchors.

## Features

- **State Machine**: INIT → BREATHING → MORPHING → INTEGRATING → PEERING → GRIEVING → CHOOSING → BUILDING
- **Circle Framework**: See, Name, Grieve, Forgive, Choose, Build
- **Nanomsg BUS**: IPC communication with blackbox
- **Peer Management**: Discovery, expiry, external address tracking
- **Extensions**: Load .so plugins at runtime
- **Terminal UI**: Interactive mode with commands
- **Daemon Mode**: Background operation with PID file
- **Signal Handling**: Graceful shutdown on SIGINT/SIGTERM

## Building

```bash
cd tools/weave
make
sudo make install
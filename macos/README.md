# Sentinel Trace for macOS

A native macOS launcher around the existing Sentinel Streamlit product. The Python agent, Hindsight integration, report generation, and investigation workflow remain unchanged.

## Build once

Requirements: macOS 13+, Xcode Command Line Tools, the existing project `.venv`, Ollama with the configured model already installed, and a configured `.env`.

From the Sentinel project folder run: `bash macos/build-app.sh`.

The builder asks for the downloaded PNG app icon and creates `.sentineltrace-build/Sentinel Trace.app`. It uses the Mac architecture on which it is built, signs the local bundle ad hoc, and opens it. Drag the app into `/Applications` for Dock access.

## Normal use

Double-click Sentinel Trace. It locates the existing project, checks for Ollama and starts its local service if needed, verifies the configured model, starts Streamlit using the existing `.venv` and `.env`, applies the `certifi` bundle when available, then opens the current interface in a native macOS window after the cream-and-blue animated launch screen.

Streamlit binds only to `127.0.0.1`. The launcher reuses a healthy Sentinel instance if already running. When the app quits, it terminates only the Ollama and Streamlit processes it started; services that were already running are left alone.

If the project is moved, the launcher checks common folders and otherwise asks you to select the folder containing `app.py` and `.venv/bin/python`.

Logs are written to `~/Library/Logs/Sentinel Trace/ollama.log` and `~/Library/Logs/Sentinel Trace/sentinel-backend.log`.

The launcher does not download a missing model. Install the configured model once through Ollama, then relaunch.

This local bundle is ad-hoc signed, not Developer ID signed or notarised for public distribution.
#!/bin/bash
set -e
# exec, so docker stop reaches the app and a running batch goes back to the queue
exec python app.py

#!/bin/bash
for pkg in $(cat ./requirements.txt); do
    pip install "$pkg" || echo "Failed to install $pkg. Skipping."
done

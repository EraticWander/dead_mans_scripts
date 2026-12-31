#!/bin/bash
apt-get update
apt-get upgrade -y
/usr/local/bin/python -m pip install --upgrade pip "setuptools>=78.1.1" wheel
pip install -r /app/requirements.txt
cd /app
clear
/usr/local/bin/python -u app.py
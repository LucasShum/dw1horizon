#!/usr/bin/env python3
"""A release build must carry the online battles server (0.0.13 shipped without it: Hagurumon's menu never opened).
Checks build.py's server address, that build.py and build_apk.py pass it to CMake, and that check_online() refuses a
build configured without it. Run: python3 tools/player/test_online_default.py"""
import os, sys, tempfile, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('player_build', os.path.join(HERE, 'build.py'))
pb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pb)

assert pb.ONLINE_URL.startswith('wss://') and pb.ONLINE_URL.endswith('/ws'), pb.ONLINE_URL
for f in ('build.py', os.path.join('android', 'build_apk.py')):
    src = open(os.path.join(HERE, f), encoding='utf-8').read()
    assert '-DHORIZON_ONLINE_URL=' in src and 'check_online(' in src, f'{f} does not pass and check the online server'

with tempfile.TemporaryDirectory() as d:
    def cache(url):
        with open(os.path.join(d, 'CMakeCache.txt'), 'w') as f:
            f.write(f'HORIZON_ONLINE_URL:STRING={url}\n')
    cache(pb.ONLINE_URL)
    pb.check_online(d, pb.ONLINE_URL)
    cache('')
    try:
        pb.check_online(d, pb.ONLINE_URL)
    except SystemExit:
        pass
    else:
        raise AssertionError('check_online accepted a build with no online server')
print('ok')

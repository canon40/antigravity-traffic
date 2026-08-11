[app]
title = Lotte
package.name = lotte
package.domain = org.antigravity
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,db,csv
version = 1.0
requirements = python3==3.11.9,hostpython3==3.11.9,kivy,requests,urllib3,charset-normalizer,idna,sqlite3
orientation = portrait
fullscreen = 0
android.api = 33
android.minapi = 21
android.ndk_api = 21
android.permissions = INTERNET
p4a.branch = v2024.01.21
android.archs = armeabi-v7a, arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1

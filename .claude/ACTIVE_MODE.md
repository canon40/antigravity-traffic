# ACTIVE AGENT MODE: fable

**Title:** Fable 오케스트레이션
**Updated:** 2026-08-28T00:56:52.1611553+09:00
**Reason:** keyword score: 트래픽 프로그램 에러 수정 후 순위 작업 깃푸시 단일 세션 코딩 branch:main
**Repo:** D:/@code/anty traffic

## Instructions for the assistant
Follow: C:\Users\hymin\.cursor\agent-stack\modes\fable.md

To auto-switch for a new task:
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.cursor\agent-stack\select-mode.ps1" -Hint "<task>" -Apply

Announce: MODE_SWITCH: fable

## Pipeline order
1. fable
2. orca
3. merge

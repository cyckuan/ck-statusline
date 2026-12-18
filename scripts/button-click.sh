#!/usr/bin/env bash
# Types the command for a clicked status-line button into the pane: usage button-click.sh PANE_ID WORD
# WORD is tmux's #{mouse_word}: [X] = /clear, [C] = /compact, [A] = /agm (brings up agent-gm).
pane="$1"; word="$2"
case "$word" in
  '[X]') cmd='/clear' ;;
  '[C]') cmd='/compact' ;;
  '[A]') cmd='/agm' ;;
  *) exit 0 ;;
esac
[[ "$pane" =~ ^%[0-9]+$ ]] || exit 0
tmux send-keys -t "$pane" -l "$cmd" && tmux send-keys -t "$pane" Enter

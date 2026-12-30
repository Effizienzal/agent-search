Output benchmarks/demo.gif

Set Shell "bash"
Set Theme "Catppuccin Mocha"
Set FontSize 16
Set Width 1100
Set Height 700
Set Padding 20
Set TypingSpeed 45ms
Set PlaybackSpeed 1.0

Hide
Type "clear"
Enter
Type "alias ags=./agent-search"
Enter
Show

Sleep 300ms
Type "ags grep \"dispatch_cli\" --limit 5"
Enter
Sleep 1200ms

Type "ags glob --tree-summary"
Enter
Sleep 1200ms

Type "ags read src/main.blood:1-20"
Enter
Sleep 1200ms

Type "ags find dispatch cli --limit 5"
Enter
Sleep 1200ms

Type "ags cache status"
Enter
Sleep 1400ms

# macOS Terminal Command Reference

Run commands from the project root (`AI-Projects`) unless a different path is shown.

## Start, navigate, and get help

```bash
# Open Terminal
open -a Terminal

# Print the current directory
pwd

# Move into the AI projects directory
cd ~/Documents/AI-Projects

# Go to a specific project directory
cd "~/Documents/AI-Projects/Engagement Summary AI"

# Go to the previous directory
cd -

# Go to the home directory
cd ~

# Go up one directory
cd ..

# Go up two directories
cd ../..

# Clear the visible terminal screen
clear

# Show command documentation
man ls

# Show a short built-in command summary
ls --help

# Search command history
history | grep "python"

# Re-run the previous command
!!
```

## List and inspect files

```bash
# List files in the current directory
ls

# List files with details
ls -l

# Include hidden files
ls -la

# Sort files by most recently modified
ls -lt

# Show file sizes in a readable format
ls -lh

# List files in a directory tree
find . -maxdepth 2 -type f

# Find files by name
find . -name "*.py"

# Find recently changed files
find . -type f -mtime -7

# Find directories by name
find . -type d -name "scripts"

# Show the contents of a text file
cat README.md

# Display a file one screen at a time
less README.md

# Show the first 20 lines
head -n 20 README.md

# Show the last 20 lines
tail -n 20 README.md

# Follow a log file while it grows
tail -f logs/app.log

# Show file type and metadata
file script.py

# Show file size
du -h script.py

# Show directory sizes
du -sh *

# Show disk usage
df -h

# Search text in files
grep -Rni "search text" .

# Search with ripgrep, if installed
rg "search text" .

# Count matching lines
grep -Rni "TODO" . | wc -l
```

## Create, copy, move, and delete files

```bash
# Create an empty file
touch new-file.txt

# Create a directory
mkdir scripts

# Create nested directories
mkdir -p data/raw/2026

# Copy a file
cp source.txt destination.txt

# Copy a directory and its contents
cp -R source-directory destination-directory

# Move or rename a file
mv old-name.txt new-name.txt

# Move a file into a directory
mv file.txt scripts/

# Delete a file
rm file.txt

# Delete an empty directory
rmdir scripts

# Preview or create an archive
tar -czf archive.tar.gz directory/

# Extract an archive
tar -xzf archive.tar.gz

# Create a zip archive
zip -r archive.zip directory/

# Extract a zip archive
unzip archive.zip
```

Use `rm -rf` only for an explicitly identified directory. It permanently deletes the directory and is not undoable.

```bash
# Example: delete one specific named directory
rm -rf /path/to/specific/temp-directory
```

## Edit files

```bash
# Open a file in nano
nano script.py

# Open or create a file in Vim
vim script.py

# Open a file or directory in VS Code
code script.py
code .

# Open Finder at the current location
open .

# Open a file with its default macOS application
open document.pdf

# Print a file to the terminal with line numbers
nl -ba script.py
```

## Permissions and ownership

```bash
# Show permissions
ls -l

# Make a shell script executable
chmod +x scripts/run.sh

# Add read/write permissions for the owner
chmod u+rw script.py

# Add execute permission to a directory
chmod u+x scripts

# Change ownership
chown username:staff script.py

# View the symbolic path of a command
which python3

# Display the absolute path of a command
command -v python3
```

## Screen, terminal, and output operations

```bash
# Clear the terminal screen while preserving scrollback
clear

# Clear the screen and scrollback
clear && printf "\033[3J"

# Stop a running command
# Press Control+C

# Suspend a running command
# Press Control+Z

# Resume the most recently suspended command
fg

# Open a new Terminal tab
# Press Command+T

# Move to the next Terminal tab
# Press Control+Tab

# Split a Terminal pane
# Press Command+D

# Search Terminal output
# Press Command+F

# Take a terminal screenshot
screencapture -i ~/Desktop/terminal-window.png

# Scroll to the top or bottom of Terminal output
# Press Command+Home or Command+End

# Run a command with a page-by-page output view
python script.py | less

# Pipe output to grep
python script.py | grep "ERROR"

# Save standard output to a file
python script.py > output.txt

# Append standard output to a file
python script.py >> output.txt

# Save output and errors to separate files
python script.py > output.txt 2> errors.txt

# Save output and errors to the same file
python script.py > output.txt 2>&1

# Redirect output to both the terminal and a file
python script.py | tee output.txt

# Monitor resource use
top

# Interactive process and resource monitor
htop
```

## Text processing

```bash
# Search case-insensitively
grep -i "error" output.txt

# Search for lines that do not match
grep -v "debug" output.txt

# Replace text in output printed by a command
cat input.txt | sed 's/old/new/g'

# Sort lines
sort output.txt

# Remove duplicate adjacent lines
sort output.txt | uniq

# Count lines, words, and characters
wc -l -w -c output.txt

# Cut a column from comma-separated output
cut -d "," -f 1,3 input.csv

# Format JSON from a file
python -m json.tool data.json
```

## Processes and system operations

```bash
# Show running processes
ps aux

# Find processes matching a name
pgrep -fl "python"

# Stop a process by PID
kill 12345

# Force-stop a process by PID
kill -9 12345

# Show environment variables
env

# Show one environment variable
echo "$PATH"

# Set a temporary environment variable
export API_KEY="your-local-value"

# Remove a temporary environment variable
unset API_KEY

# Show uptime
uptime

# Show macOS system information
system_profiler SPSoftwareDataType
```

## Python projects

```bash
# Check Python versions
python3 --version

# Create a virtual environment
python3 -m venv .venv

# Activate a virtual environment
source .venv/bin/activate

# Deactivate a virtual environment
deactivate

# Install project requirements
python -m pip install -r requirements.txt

# Install one package
python -m pip install requests

# Save installed packages
python -m pip freeze > requirements.txt

# Run a script
python scripts/query_hazard_by_postcode.py --postcode 2000

# Run tests
python -m unittest discover

# Run pytest, if installed
python -m pytest

# Format Python code with Ruff, if installed
ruff format .

# Check Python code with Ruff, if installed
ruff check .
```

## Git operations

```bash
# Show repository status
git status

# Show recent commits
git log --oneline -10

# Show current changes
git diff

# Stage a file
git add scripts/query_hazard_by_postcode.py

# Stage all changes
git add .

# Commit staged changes
git commit -m "Describe the change"

# Push the current branch
git push

# Pull the latest changes
git pull

# Create and switch to a branch
git switch -c feature-name

# Switch branches
git switch main

# Show branches
git branch

# Restore a file to its last committed state
git restore script.py

# Remove a file from the staging area
git restore --staged script.py

# Preview a concise repository diff
git diff --stat
```

## Network and downloads

```bash
# Download a file
curl -L "https://example.com/file.zip" -o file.zip

# Download and show HTTP headers
curl -I "https://example.com"

# Test whether a host responds
ping -c 4 example.com

# Check DNS
dig example.com

# Show the local IP address
ipconfig getifaddr en0

# Show listening ports
sudo lsof -nP -iTCP -sTCP:LISTEN

# Start a local HTTP server
python3 -m http.server 8000
```

## macOS-specific operations

```bash
# Copy terminal output or text to the clipboard
echo "hello" | pbcopy

# Paste clipboard text into the terminal
pbpaste

# Copy file contents to the clipboard
pbcopy < file.txt

# Find an application
mdfind "kMDItemKind == 'Application'"

# Open a URL
open "https://example.com"

# Lock the screen
osascript -e 'tell application "System Events" to keystroke "q" using {control down, command down}'

# Restart Finder
killall Finder

# Hide an application
osascript -e 'tell application "System Events" to set visible of process "Safari" to false'
```

## Useful shell shortcuts

| Shortcut | Action |
| --- | --- |
| `Tab` | Complete a file or command name |
| `Control+A` | Move to the start of the line |
| `Control+E` | Move to the end of the line |
| `Control+U` | Delete from the cursor to the start of the line |
| `Control+K` | Delete from the cursor to the end of the line |
| `Control+W` | Delete the previous word |
| `Control+L` | Clear the terminal screen |
| `Control+R` | Search command history |
| `Control+C` | Cancel the current command |
| `Control+D` | Exit the shell |
| `Command+K` | Clear Terminal scrollback |

## Safe one-liners for AI-project folders

```bash
# Count Python files
find . -name "*.py" -type f | wc -l

# Show only files larger than 10 MB
find . -type f -size +10M

# Find recently modified Python files
find . -name "*.py" -type f -mtime -1

# Find files containing an API key variable name
rg -n "API_KEY|TOKEN|SECRET" --glob "*.py" --glob "*.json" .

# List virtual environments
find . -type d -name ".venv"

# Create a dated backup of a file
cp script.py "script-$(date +%Y%m%d-%H%M%S).py"

# Create a dated export directory
mkdir -p "exports/$(date +%Y-%m-%d)"

# Remove Python cache directories from a specific project tree
find . -type d -name "__pycache__" -prune -exec rm -rf {} +

# Check before deleting generated cache directories
find . -type d -name "__pycache__"
```

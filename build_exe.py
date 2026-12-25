import PyInstaller.__main__
import os
import customtkinter

# Collect customtkinter theme/data files (json/tcl)
ctk_path = os.path.dirname(customtkinter.__file__)

# Pure-Python Option B build: no longer bundles the 73 MB .NET JALM.Service.exe binary
args = [
    'main.py',                   # Entry point
    '--name=JALM',               # Name of the output EXE
    '--onefile',                 # Bundle into a single executable
    '--noconsole',               # Don't show the command prompt when running
    '--clean',                   # Clean cache before build
    f'--add-data={ctk_path};customtkinter/',
    '--hidden-import=PIL._tkinter_guess_binary',
    '--hidden-import=matplotlib.backends.backend_tkagg',
]

print("Starting pure-Python build for JALM.exe...")
print(f"Using customtkinter from: {ctk_path}")

PyInstaller.__main__.run(args)

print("\nBuild complete! Check the 'dist' folder for JALM.exe")

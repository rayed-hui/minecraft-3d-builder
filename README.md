# MC Image Builder

## What this app does

MC Image Builder converts a normal image into Minecraft pixel art and places it into your world with RCON. It reads the world terrain, renders a top-down map, lets you choose a placement point, and then sends `setblock` commands to build the image at the selected coordinates.

## Requirements

- Windows 10 or Windows 11
- Python 3.10+
- A Minecraft Java world folder
- A Minecraft server with RCON enabled

Python 3.12 is the recommended version on Windows for this project. On this machine, `amulet-core` installed successfully with Python 3.12 while newer interpreters did not.

## Installation steps

1. Install Python 3.10+
2. Install the required packages:

   ```bash
   pip install customtkinter Pillow amulet-core mcrcon pyinstaller
   ```

   If you have multiple Python versions installed, use Python 3.12 explicitly:

   ```bash
   py -3.12 -m pip install customtkinter Pillow amulet-core mcrcon pyinstaller
   ```

3. Edit `config.py` and set your RCON password
4. Enable RCON in `server.properties` with these exact lines:

   ```properties
   enable-rcon=true
   rcon.port=25575
   rcon.password=yourpassword
   ```

5. Restart Minecraft server
6. Run:

   ```bash
   py -3.12 main.py
   ```

## How to build the EXE

- Double click `build.bat`
- Find `MCImageBuilder.exe` in the `dist/` folder

## How to use the app

1. Open the app with `python main.py`
   If you have multiple Python versions installed, use `py -3.12 main.py`
2. Click **Load World Folder** and choose your Minecraft world folder
3. Wait for the terrain map to finish rendering
4. Click **Pick Image** and select the image you want to build
5. Adjust the resolution slider to choose the build size
6. Click the map to set the X and Z placement point
7. Confirm or change the Y value
8. Optionally click **Test Connection**
9. Click **BUILD**
10. Wait for the progress bar to finish and confirm the success message

## Troubleshooting

### RCON connection failed

- Make sure your Minecraft server is running
- Confirm `config.py` matches your `server.properties` values
- Check that these exact lines exist:

  ```properties
  enable-rcon=true
  rcon.port=25575
  rcon.password=yourpassword
  ```

- Restart the server after editing `server.properties`
- If the server is remote, update `RCON_HOST` in `config.py`

### Map not rendering

- Make sure you selected the root folder of the Minecraft world
- Confirm the world contains a `region` folder with `.mca` files
- Large worlds can take longer because the app scans the top block of each column
- If the world is damaged or heavily modded, `amulet-core` may fail to parse some data
- If you are using Python 3.13 or 3.14, try Python 3.12 instead

### Blocks placed in wrong location

- Click the map again to refine the starting point
- Double check the X, Y, and Z coordinates shown in the app
- Make sure you loaded the correct world before building
- Remember the image is placed outward from the selected point along positive X and positive Z

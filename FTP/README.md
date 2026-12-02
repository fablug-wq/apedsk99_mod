# Disk images for the FTP server

Copy these two files to the folder of the FTP server set in `ACFG.DSK`, the one `FGET` and `FPUT` use.

- `BLANK.DSK`: an empty disk, DS/SD, 40 tracks, 720 sectors (180 KB), not protected, volume `BLANK`. APEDSK COMMANDER's FCTN-N fetches it, mounts it and renames it to the new name, volume included.
- `TEMP.DSK`: the same empty disk, volume `TEMP`. When the commander moves or copies an image to another folder (FCTN-M, FCTN-C), the image goes to the server as `TEMP.DSK` and is fetched back from there, so the server never keeps more than this one name. The commander overwrites it each time; the copy here only makes sure the name exists from the start.

Both made with xdm99: `xdm99.py BLANK.DSK --initialize DSSD -n BLANK`.

# EngInventory user manual

**Jr Rob Saluday | November 26, 2026**

## Start the app

From the source checkout with Python 3.11 and uv available, run:

`uv sync --locked`

`uv run --locked python -m src.main`

At the first launch, choose a login name, display name, and a password of at least 15 characters. Confirm it to create the first Admin. Use **Accounts → Register Borrower** to create Student and Faculty logins. Keep the school ID as written, including leading zeroes.

For rehearsal, start the separate demonstration database:

`uv run --locked python -m src.main --demo`

| Role | Sign-in name |
| --- | --- |
| Admin | demo-admin |
| Student | demo-student |
| Faculty | demo-faculty |

The demonstration password is **EngInventory demo only** for all three. The demo keeps changes in its own data folder. Use these public credentials for demonstration data.

## Windows installation

Once the versioned installer is available, run the approved Setup executable, follow the prompts, and open EngInventory from its Start Menu shortcut. Create the first Admin at the locked catalog. The installer and its clean-VM verification are pending.

<!-- page -->

# 02 · Add, find, and lend equipment

## Add equipment and a photo

1. Sign in as Admin and select **Add Item**.
2. Enter the name, category, manufacturer, model, serial number, quantity, condition, storage location, and acquisition date. The app assigns the Item ID.
3. Choose an actual photo of the equipment in JPG or PNG format, up to 2 MB. Check the preview and select **Save**.
4. Select the new catalog row. Confirm the thumbnail in the table and the larger photo in the details pane.

## Find equipment

Use the search field to type a name prefix, Item ID, or serial number. Choose a category to narrow the results. Quantity reflects the displayed condition row. Available indicates what someone can borrow immediately.

## Borrow or join the waitlist

Select the equipment’s Good row and choose **Borrow**. Enter the purpose and due date, then save. A Student or Faculty login uses the account’s borrower identity. An Admin can record lending using borrower information.

At zero availability, choose **Join Waitlist**. A Good return can reserve a unit for the earliest waiting request. Select **Tools → Ready for Pickup** to find a prepared reservation. Open the item details and choose the pickup action. Verify the borrower ID and loan details before saving.

## Return and undo

Choose an active loan in the item details and select **Return**. Pick Good, Damaged, or Lost, then save. An Admin can choose **Undo Last Return** for the most recent eligible Admin return in the current session. The confirmation describes which loan is being reopened.

<!-- page -->

# 03 · Reports, backups, and tools

## CSV and backup files

Use **Reports** as Admin to export current inventory or loan history. Select a target file. Loan history supports a Philippine-date range.

Choose **Data → Create Backup** and save the ZIP. The archive bundles the database and referenced equipment photos. For restore, choose **Data → Restore Backup**, select the archive, and confirm the replacement. Reopen the session using credentials from the restored backup. Keep custom route layout files with your deployment records.

## Tools

| Action | Use |
| --- | --- |
| Ready for Pickup | See prepared holds. Admin sees all, borrowers see their own. |
| Inventory Statistics | Admin checks total loans per item and the current share of serviceable units out on loan. |
| Scan Item ID | Focus the field, then scan a code using a keyboard-mode scanner. You can also type or paste the numeric ID and press Enter. |
| Storage Route | Select the item and open the route. Demo mode shows a fictional lab map. Production uses the verified layout file. |
| Dark Mode | Toggle the app’s dark palette for the session. |

Use the QR sample below to rehearse. Its payload is **1**. Open the dialog, scan or type the value, and verify that Digital Multimeter is selected.

<!-- qrlab -->

<!-- page -->

# 04 · Configure a route and keep local data

## Set up a real lab route

Copy the structure of `src/demo_layout.json` into `storage_layout.json` in the live inventory data folder. Replace the fictional waypoints with the verified lab counter, reachable aisle junctions, and rack access points.

Map each rack prefix to its access waypoint. For example, `Rack A / Shelf 2` and `Rack A / Shelf 3` can both use the mapping for `Rack A`. Give a separately accessed rack face its own waypoint. Walk each planned route before presenting it.

| Platform | Live data folder |
| --- | --- |
| Windows | %LOCALAPPDATA%\EngInventory |
| macOS | ~/Library/Application Support/EngInventory |
| Linux | $XDG_DATA_HOME/EngInventory, or ~/.local/share/EngInventory |

The sibling `EngInventory-demo` directory contains the demonstration database. To start a fresh rehearsal, close the demo and rename that directory before relaunching with `--demo`. Renaming preserves the previous demo data.

## Uninstall on Windows

Before removing the installed app, save a backup to a folder you can find later. Open **Windows Settings → Apps → Installed apps**, locate EngInventory, and choose **Uninstall** once the installer is in use. Check the local data folder afterward and retain it if the records are still needed. The clean-VM checklist includes verification of the final removal behavior.

## Common checks

- If the app says it is already open, return to the running app or close it before starting another session in the same data directory.
- If a scan gives no result, check the printed payload and try the displayed catalog Item ID.
- If a route cannot be found, check the storage label and confirm that it maps to an accessible waypoint.

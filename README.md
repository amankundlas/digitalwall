# Family frame

A photo frame and family calendar for a wall screen, run from one small container at home. It shows your photos with a clock, weather and the next 7 days, plus lists, chores with stars, and a meal plan. Phones on the same Wi-Fi get their own page.

> **Home network only. There is no login.** Anyone on your Wi-Fi can see the photos and calendar and change lists, chores and meals. If you connect home devices, they can also watch the cameras and use the lights, speakers, thermostat and locks you add. A 4-digit PIN protects calendar changes, any camera you mark `pin: true`, and doors if you turn that on. Never open its port to the internet. To use it away from home, use a VPN such as Tailscale or WireGuard.

## Try it with sample data

You need Docker with Compose 2.24 or newer.

```
git clone https://github.com/amankundlas/digitalwall.git
cd digitalwall
docker compose up -d --build
```

Open `http://localhost:8080`, or `http://<computer's IP address>:8080` from another device. A phone gets the phone page by itself. Add `?wall` or `?phone` to the address to choose. The sample PIN is **1234**, and sample changes reset when it restarts on a new day.

On the wall, the arrow at the top right of the photo hides the calendar so the photo fills the space. Tap it again to bring the calendar back. Each screen remembers its own choice.

## Use your own

```
cp config/config.example.yaml config/config.yaml
cp .env.example .env
```

- **`config/config.yaml`**: everything visible. Set `demo: false`, your ZIP code, people, lists and calendars.
- **`.env`**: everything private: the PIN, photo folder, links and keys. Git ignores both files.

Then run `docker compose up -d`. Run it again after changing `.env`. After changing only `config.yaml`, `docker compose restart` is enough. If a setting is wrong, `docker compose logs` says which one.

If the log shows a permission error for `/data`, run `id` and put your numbers in `PUID` and `PGID` in `.env`.

### Photos

Use either or both. Sample photos show until yours are ready.

- **A folder:** set `PHOTOS_DIR` in `.env`. JPEG, PNG, WebP and iPhone HEIC all work, including subfolders. It is mounted read-only, so the frame cannot change or delete anything. New photos appear within 5 minutes.
- **A Google Photos album:** in Google Photos, open the album, choose Share, then Create link. Put the link in `.env` as `GOOGLE_PHOTOS_ALBUM`, and set `google_albums: [GOOGLE_PHOTOS_ALBUM]` in `config.yaml`. It is checked every hour, and videos are skipped.
  - Anyone with that link can see the album.
  - Google has no official way to do this, so it could stop working one day. The frame would then keep showing the photos it has saved.
  - Up to 6,000 items are used. Under **Display** on the wall, choose a mix, mostly recent photos, newest or oldest first. The first load can take several minutes.

If the folder is suddenly empty or missing, such as an unplugged drive, the saved copies stay on screen.

### Google calendars (two-way)

You do this once, with one Google account. It covers every account in the family.

1. Open <https://console.cloud.google.com>, create a project, and turn on the **Google Calendar API**.
2. Open **Google Auth Platform**. Choose **External** as the audience, then **Publish app** so it says **In production**. In "Testing", Google signs you out every 7 days.
3. Under **Clients**, create a client of type **Desktop app**. Put its ID and secret in `.env`, and set `FRAME_PIN`.
4. Set `demo: false` in `config.yaml`, then run `docker compose up -d`.
5. On a computer, open `http://<frame address>:8080/setup`. For each account, type a nickname such as Mom and sign in. Google warns that the app is not verified. It is your own app, so choose **Advanced**, then continue. At the end the browser may say the page can't be reached. Copy that page's address into the box on the setup page.
6. The account's main calendar appears on the frame under its nickname. The setup page also lists its other calendars, each with a line to copy into `config.yaml`. Run `docker compose restart` after adding any.

The frame can add and change events but has no way to delete them. Changing a repeating event changes that day only. Add `edit: false` to a calendar to make it view-only.

### People and lists

Anyone at home can add a person with their own chore list on the **Chores** screen, and a list on the **Lists** screen, from the wall or a phone. Those can be removed there too. The ones in `config.yaml` can only be changed there.

### iCloud, Outlook and other links (view-only)

Put the link in `.env` and its **name** in `config.yaml`:

```yaml
  - {name: iCloud, color: "#7FD1AE", type: ical, url_env: ICLOUD_CALENDAR}
```

- **iCloud:** in the Calendar app, tap ⓘ beside the calendar, turn on **Public Calendar**, then share the link.
- **Outlook:** on the web, open Settings, Calendar, Shared calendars, **Publish a calendar**, and copy the ICS link. Some workplaces turn this off.

Anyone with one of these links can read that calendar, so treat it like a password. The providers can take a few hours to pass on changes.

### Home devices (Nest, lights, speakers, locks and more)

These come through [Home Assistant](https://www.home-assistant.io), a free app that runs beside the frame and works with most brands. Google does not let a page like this control Google Home directly. Nest works, and other brands connect to Home Assistant themselves.

1. Start it, then open `http://<frame address>:8123` and create your account:
   ```
   docker compose -f docker-compose.home.yml up -d
   ```
2. Add your devices under **Settings, Devices & services, Add integration**. For Nest, choose **Nest** and follow [its guide](https://www.home-assistant.io/integrations/nest/):
   - Google charges US$5 once, per account. It is not refunded.
   - Use the personal Gmail account that owns the Nest devices. Google Workspace accounts do not work, and the account cannot be changed later.
   - You can use the same Google Cloud project as the calendars. The guide has you create a second client there, of type **Web application**.
   - The 1st and 2nd generation Nest Learning Thermostats, Nest temperature sensors, and Nest smoke alarms are not supported.
3. In Home Assistant, open your profile, then **Security**, and create a **long-lived access token**. Put it in `.env` as `HOME_ASSISTANT_TOKEN`. It can control everything in Home Assistant, so keep it private. The frame never sends it to the browser, and only uses the devices you list.
4. In `config.yaml`, set `url: http://host.docker.internal:8123` under `home_assistant`, then run `docker compose up -d`.
5. Open `/setup` on the frame. It lists each device with a line to copy into `config.yaml`. Add the ones you want, then run `docker compose restart`.

A **Devices** button then appears. Lights that can dim get a brightness slider, and color lights a few colors. Fans get a speed, blinds a position, and robot vacuums start and go home. Sensors show their reading. Add `room: Kitchen` to a device to group the screen by room. Speakers and TVs get volume, mute, play, pause and skip, as far as each one allows. Choose what to play from your phone or by voice, as before. Unlocking a door or opening a garage always asks "are you sure". Set `doors_need_pin: true` to ask for the PIN too. Live camera views stop after 5 minutes. Add `pin: true` to a camera, such as one in a bedroom, to show nothing from it until the PIN is entered. The PIN unlocks that one screen for 5 minutes.

**Doorbell and movement alerts:** the setup page also lists what can alert you. Copy a line under `alerts` in `home_assistant`, and the wall shows it within a few seconds, with the camera if you name one. This works on the wall screen only; phones get theirs from the Google Home or Home Assistant app. A chime needs a speaker on the wall screen. In Home Assistant, check that your doorbell reports a press before relying on this, as some models do not.

If the frame cannot reach Home Assistant, a firewall on the computer may be blocking it. Allow port 8123 from Docker, or use the computer's own IP address in `url`.

## Games

**Games** on the wall has eight touch games: fruit slicing, memory match, balloon pop, air hockey, four in a row, pool, chess and 2048. They need no internet. Each runs in a sandbox that cannot read the calendar, photos or cameras, or use any device. A game closes after 10 minutes without a touch.

2048 is by Gabriele Cirulli and the chess player is GarboChess, both under the MIT license. The license files are beside them in `app/games`.

## When something is offline

The frame keeps the last good calendar, weather and photos on disk and shows them until the source is back, even after a restart. Tap **Display** to see when each one last updated and what is wrong.

## Backups

Lists, chores, stars, meals and frame-only events are backed up daily to `data/backups`, for 14 days. Copy that folder to another computer now and then. To restore, run `docker compose down`, delete `data/frame.db-wal` and `data/frame.db-shm`, copy a backup over `data/frame.db`, then start again.

`data` also holds your Google sign-in. Keep it private.

## Update

```
git pull
docker compose up -d --build
```

The wall screen reloads by itself.

## PC and Raspberry Pi

`docker compose up --build` builds for the machine it runs on, amd64 or arm64. To build one image for both on a single computer, that computer needs QEMU emulation and Docker's containerd image store:

```
docker run --privileged --rm tonistiigi/binfmt --install arm64
docker compose -f docker-compose.yml -f docker-compose.multiarch.yml build
```

## Later: Raspberry Pi wall screen

An outline for the next phase, not yet tested on a Pi. The Pi only shows the page, so the container can stay on another computer.

1. Install Raspberry Pi OS (64-bit, with desktop) and set it to log in to the desktop by itself.
2. Connect the monitor by HDMI, and by USB for touch.
3. Start Chromium at login by adding this to `~/.config/labwc/autostart`:
   ```
   chromium --kiosk --noerrdialogs --disable-infobars --password-store=basic --autoplay-policy=no-user-gesture-required "http://<frame address>:8080/?wall" &
   ```
4. Set `hide_mouse: true` in `config.yaml`.
5. Night mode shows a dim clock. To turn the panel fully off instead, run `wlopm --off '*'` and `wlopm --on '*'` on a schedule.
6. If photo changes stutter, set `crossfade: false`.

## Tests

```
pip install -r requirements.txt pytest
pytest
```

They cover repeating events, moved and cancelled dates, all-day events, time zones, both yearly clock changes, a pretend Google with two accounts, a pretend Home Assistant, photo rotation, offline behavior, and checks that no link, key or PIN reaches the browser.

## Credits

Weather by [Open-Meteo](https://open-meteo.com). Font: Hanken Grotesk, under the Open Font License. Sample photos from Unsplash, by way of [Lorem Picsum](https://picsum.photos).

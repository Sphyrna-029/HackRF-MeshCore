# HackRF-MeshCore

MeshCore client and relay for the HackRF One + PortaPack with Mayhem firmware.

A custom [PortaPack Mayhem](https://github.com/portapack-mayhem/mayhem-firmware) build with a
**MeshCore** app: two-way group chat on MeshCore channels, a signed announce so other nodes list
the PortaPack as a contact, and a relay mode that repeats packets like a MeshCore repeater.

| Chat | Setup | Channels | First start |
|:---:|:---:|:---:|:---:|
| <img src="screenshots/chat.png" width="200" alt="Chat screen with a received message and the node's own announce"> | <img src="screenshots/setup.png" width="200" alt="Setup screen"> | <img src="screenshots/channels.png" width="200" alt="Channel list"> | <img src="screenshots/first-start.png" width="200" alt="Empty chat on first start"> |

## Features

- **Group chat**: send and receive on the Public channel, hashtag channels (`#name`) and private
  channels with their own key. Messages show as bubbles with the sender, time and signal.
  Your own messages show `sending...`, then `sent`, then `heard Nx` once repeaters pass them on.
- **Announce**: a signed MeshCore advert (chat node, your name) makes the PortaPack show up in
  other nodes' contact lists. The Ed25519 identity is generated on the device from receiver noise.
- **Relay mode**: repeats other nodes' packets as MeshCore's `simple_repeater` does.
- **Radio**:
  - Listens before it talks.
  - Automatic gain.
  - Automatic correction of the HackRF's frequency error, measured from received packets.
  - Optional packet log on the SD card.

### Radio settings

| | |
|---|---|
| Modulation | LoRa, bandwidth 62.5 kHz, **SF7**, sync word 0x12 |
| Coding rate | receives 4/5 to 4/8, sends 4/5 |
| Frequency | any from 860 to 930 MHz (MeshCore US/Canada preset: 910.525 MHz) |

Your mesh has to use **BW 62.5 kHz and SF7**. To check, look in your MeshCore companion app
under Settings → Radio.

## Requirements

- A HackRF One with a PortaPack (H1/H2/H4M). The HackRF Pro (PRALINE) is not supported by this
  build.
- A microSD card in the PortaPack.

## Setup

### 1. Install the firmware

The firmware and the apps on the SD card must come from the same build. Install the whole
package, as below. Don't copy single app files from other builds.

**Mayhem 2.x (has Flash Utility):**

1. Download [`firmware/mayhem-meshcore-chat_OCI.ppfw.tar`](firmware/mayhem-meshcore-chat_OCI.ppfw.tar).
2. Copy it to the `/FIRMWARE` folder on the PortaPack's microSD card. Either use a card reader,
   or connect the PortaPack over USB and choose *Utilities → SD Over USB* (press reset when done).
3. On the PortaPack, open *Utilities → Flash Utility*, pick `mayhem-meshcore-chat_OCI.ppfw.tar` and
   confirm. It unpacks the apps into `/APPS`, flashes the firmware and restarts (about a minute).

**Older Mayhem (no Flash Utility, e.g. v1.x):**

1. Install the HackRF host tools (`hackrf_spiflash`).
2. On the PortaPack, choose *HackRF* in the main menu, then connect USB.
3. Optional: back up the current firmware with `hackrf_spiflash -l 1048576 -r backup.bin`.
4. Flash: `hackrf_spiflash -w firmware/mayhem-meshcore-chat-firmware.bin`, then press reset.
5. Copy the apps to the SD card. Run `tar -xf firmware/mayhem-meshcore-chat_OCI.ppfw.tar APPS`,
   then copy the `APPS` folder to the root of the card, replacing the old one.

If the PortaPack no longer boots, use the recovery steps in the
[Mayhem wiki](https://github.com/portapack-mayhem/mayhem-firmware/wiki).

### 2. First start

Open **Transceiver → MeshCore**. Setup opens the first time:

| Setting | |
|---|---|
| **Name** | Shown to others; messages go out as `name: text`. |
| **Frequency** | Your mesh's frequency, exactly as in your companion app. |
| **TX power** | HackRF TX gain, 0 to 47 dB (default 30). **Amp** adds the RF amplifier (off by default). |
| **Auto TX freq fix** | Corrects the transmit frequency by the average offset of received packets. Keep it on. |
| **Announce at start** | Sends an announce 5 to 60 s after the app starts. |
| **Relay** | Act as a repeater (see below). |
| **Log packets to SD** | Writes every packet to `/LOGS/LORA_RX.TXT`. |
| **Node ID** | The first 4 bytes of the node's public key. |

Press **Save**. **Announce** saves and announces at once.

### 3. Chat

- **Channel button** (top left) opens the channel list: unread counts, and *Add a #channel*.
- **Write** opens the keyboard. The message goes out on the selected channel after the channel is
  quiet (up to 3 s wait).
- **Gear** opens Setup.
- The **RX / WAIT / TX** box and the bar below it show what the radio is doing and the signal level.
- The **status line** shows the frequency, packets heard, the last SNR and, with relay on, the
  number of packets relayed.
- To scroll the conversation, turn the encoder or drag with a finger.

### Channels

Public is built in. To add more channels, put one per line in `/LORA/CHANNELS.TXT` on the SD card
(up to 15, names up to 16 characters):

```
#hashtag-channel
MyGroup=0123456789abcdef0123456789abcdef
```

- `#name` lines are hashtag channels. The key comes from the name, as in the MeshCore app.
  *Add a #channel* writes these lines for you, in lower case.
- `name=key` lines are private channels with a 32-hex-digit (16-byte) channel secret.

### Relay mode

With **Relay (act as repeater)** on, the PortaPack repeats other nodes' packets using the rules of
MeshCore's `simple_repeater` with its default settings:

- **Flood packets** (messages, announces, acks, paths, requests) are repeated once each, with this
  node's hash added to the path. Announces stop at 8 hops, everything else at 63.
- **Delay**: a random delay of up to 2.5 packet airtimes before sending, then listen-before-talk.
- **Direct packets** are passed on when this node is the next hop on their path.
- **Not repeated**: region-scoped floods (no regions are set up here), traces, the node's own
  packets, and anything while Setup is open.

Relaying needs the node ID. If there isn't one yet, turning relay on sends an announce, which
creates it. The HackRF cannot listen while it transmits, so on a busy mesh relaying costs it
some received messages.

### Identity and clock

- The identity (Ed25519 key pair) and the time of the last announce are kept in
  `/SETTINGS/meshcore_id.ini`. **That file holds the private key.** Keep it, or the node gets a new
  identity. Don't share it.
- If the PortaPack's clock isn't set, message times come from the first received message (UTC).
  To see local times, set the clock under *Settings → Date/Time*.

### Files on the SD card

| File | |
|---|---|
| `/SETTINGS/rx_lora.ini` | app settings |
| `/SETTINGS/meshcore_id.ini` | node identity (private key) |
| `/LORA/CHANNELS.TXT` | extra channels |
| `/LOGS/LORA_RX.TXT` | packet log: time, CRC, SNR, frequency offset, gain, type, text, raw hex |

## Limitations

- SF7 / BW 62.5 kHz only.
- Group channels, announces and relaying only. There are no direct messages or contact list yet.
- **Transmitting is your responsibility.** The HackRF is not a certified radio, so follow your
  local regulations and keep the power modest. The defaults are 30 dB gain with the amp off.

## Build from source

The changes are one patch, [`patches/meshcore-chat.patch`](patches/meshcore-chat.patch). It applies
to davidbullado's MeshCore RX branch of Mayhem at commit `01be37d`.

```sh
git clone https://github.com/davidbullado/portapack-mayhem.git mayhem
cd mayhem
git checkout 01be37d
git submodule update --init --recursive
git apply ../HackRF-MeshCore/patches/meshcore-chat.patch
mkdir build && cd build
cmake -G Ninja ..
ninja ppfw
```

The build writes `build/firmware/portapack-mayhem_OCI.ppfw.tar` (firmware and apps) and
`build/firmware/portapack-mayhem-firmware.bin`.

**Toolchain:**
- `arm-none-eabi` GCC 9.2.1 (9-2019-q4), the version Mayhem uses.
- CMake 3.x.
- `dfu-suffix` from dfu-util. Alternatively, put [`tools/dfu-suffix`](tools/dfu-suffix) on `PATH`.

**Notes:**
- After a change to the baseband only, delete `build/firmware/application/application.bin` before
  building. Otherwise the apps keep the old baseband image.
- The app and its baseband image must fit in 40960 bytes together, and about 300 bytes are left.
  The MeshCore protocol and the crypto (AES-128, HMAC-SHA256, SHA-512, Ed25519) are in the main
  firmware for that reason.

### How it works

- **Receive**: the LoRa demodulator runs in the app's M4 baseband image. It is the MeshCore RX
  app's decoder, set to SF7.
- **Transmit**: the app encodes the packet into chirp symbols (whitening, Hamming code,
  interleaving, Gray mapping). The same baseband image then generates the chirps at 2 MS/s,
  500 kHz above the tuned frequency.

### Host tests

[`simtest/`](simtest) runs the firmware's decoder, encoder, crypto and relay code on a PC.

```sh
cd simtest
MAYHEM=/path/to/mayhem ./build.sh          # needs g++
./relay_test                               # relay rules, seen table, send queue
python3 crypto_check.py ./crypto_test      # vs Python hashlib / cryptography
python3 tx_check.py /tmp/lora-work         # TX chain: packets, symbols, modulator -> receiver
python3 run_tests.py /tmp/lora-work        # RX sweep over SNR and frequency offset
```

The Python tests need `numpy` and `cryptography`.

### USB shell helper

[`tools/pp.py`](tools/pp.py) drives Mayhem's USB serial shell. It made the screenshots above.

```sh
python3 tools/pp.py shot screen.png        # screenshot
python3 tools/pp.py app lora_rx            # start the MeshCore app
python3 tools/pp.py touch 210 290          # tap (screen coordinates)
python3 tools/pp.py flash /FIRMWARE/mayhem-meshcore-chat_OCI.ppfw.tar
```

Don't use `put`: uploading files through the shell (`fwb`) hung the PortaPack in testing.

## Firmware files

| File | SHA-256 |
|---|---|
| `mayhem-meshcore-chat_OCI.ppfw.tar` | `833fbb549f064ad2f44b44a9ac11d0e38664f329af48c8ef4e69ff4e65cc632c` |
| `mayhem-meshcore-chat-firmware.bin` | `6ee7f2534f8f2ff89eb01cff32f8d81c5a210678c8454e13f3a225915908b235` |

## Credits

- [PortaPack Mayhem](https://github.com/portapack-mayhem/mayhem-firmware).
- The MeshCore RX app and LoRa decoder by davidbullado
  ([portapack-mayhem, branch `meshcore-rx`](https://github.com/davidbullado/portapack-mayhem/tree/meshcore-rx);
  Mayhem PR #3434). This project builds on it.
- [MeshCore](https://github.com/meshcore-dev/MeshCore): the protocol and repeater rules.
- [TweetNaCl](https://tweetnacl.cr.yp.to/) (public domain): the Ed25519 arithmetic.

## License

GPL, as PortaPack Mayhem. The repository is under the GPL-3.0 ([LICENSE](LICENSE)), and the
source files in the patch carry GPL-2.0-or-later headers.

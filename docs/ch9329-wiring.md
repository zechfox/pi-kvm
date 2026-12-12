# Raspberry Pi 2B to CH9329 wiring

The documented connection uses the Raspberry Pi 2 Model B's primary UART to control
the CH9329. All Pi pin numbers below are **physical positions on the 40-pin header**;
GPIO14 and GPIO15 are the corresponding BCM GPIO numbers.

## Pin mapping

| Raspberry Pi 2B physical pin | Pi signal | CH9329 pin | Connection |
| ---: | --- | --- | --- |
| 2 or 4 | 5V | 5V | Supply only if another USB 5V source is not connected to this rail; see below |
| 6 | GND | GND | Common ground |
| 8 | GPIO14 / TXD | RXD | Pi transmit to CH9329 receive |
| 10 | GPIO15 / RXD | TXD | Direct for 3.3V TXD; use level conversion for 5V TXD |

TX and RX are crossed: **Pi TXD → CH9329 RXD** and **CH9329 TXD → Pi RXD**.
No CTS or RTS connection is required for this link.

## Finding pin 1

Hold the Pi with the component side up, the GPIO header along the top edge, and the
USB/Ethernet connectors on the right. Pin 1 (3.3V) is the leftmost pin of the two-row
header, nearest the centre of the board. Pin 2 (5V) is directly above it. In this orientation, pins
2, 4, 6, 8, and 10 are the row nearest the top edge; pins 1, 3, 5, 7, and 9 are the
row nearest the centre of the board.

```text
GPIO header, viewed from above

top edge
  2   4   6   8   10  ...  40
  1   3   5   7    9  ...  39
  ^
  pin 1 is here, nearest the centre of the board
```

## Power and logic-level checks

The user confirmed that the project CH9329 board has a 5V supply pin and accepts 5V
power. Its exact variant, UART logic levels, and USB power routing remain unverified.
Connect the Pi 5V pin only if another USB 5V source is not connected to the same rail.
If the target computer powers the CH9329 through USB, leave the Pi 5V wire disconnected.
Do not tie two independent 5V supplies together, because that can backfeed one supply
into the other. Account for the target USB connection when choosing the power source.

The Raspberry Pi UART GPIOs are 3.3V-only and are not 5V tolerant. A 5V supply input
on the CH9329 board does not by itself confirm the voltage produced by its TXD output.
Before making the Pi pin 10 connection, confirm that the module's TXD output uses
3.3V logic. If it is a 5V UART output, add a suitable
level shifter or voltage divider between CH9329 TXD and Pi pin 10. Pi TXD is 3.3V logic;
confirm that the module's RXD accepts 3.3V signals while powered at 5V.

Make wiring changes with both boards unpowered. Do not connect a CH9329 USB 5V output
and the Pi 5V rail together unless the power arrangement has been verified for the
specific board and USB connection.

## Serial configuration

The installed module responds at **9600 baud, 8N1**, on `/dev/serial0`, which maps
to `/dev/ttyAMA0` on this Pi 2B. The [software installer](../software/README.md)
enables UART hardware, removes the serial console from the kernel command line,
and masks `serial-getty@ttyAMA0.service`. Reboot after installation so the kernel
also releases the port. On other installations, `sudo raspi-config` can disable
the serial login console and enable serial hardware. Confirm the UART path and
module baud rate if replacing either board.

The chip reported version `0x38` and an active USB connection during deployment.
Successful UART communication does not measure the TXD voltage; the electrical
checks above still apply when wiring or replacing hardware.

Reference: [Raspberry Pi UART pinout](https://pinout.xyz/pinout/uart).

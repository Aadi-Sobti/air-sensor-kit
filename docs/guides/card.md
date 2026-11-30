# Instruction card (DRAFT for founder approval: M10)

Source of truth: `docs/USER_FLOW.md`. This file is only the printed wording. `<site>` = the project's domain (TBD).
The two per-kit stickers (SETUP, OWNER) come from `tools/provision.py`; the card has a blank spot for each.
Spanish needs a native speaker's review before printing. Wire colors: decision #2 (2026-11-22). The full guide with a
wiring diagram is the site page `/guide` (`?lang=es` for Spanish); the card could carry a small QR to it (space permitting).

Changes vs USER_FLOW (need approval):
- Phone step 3 adds a fallback for the founder's 2026-11-22 iPhone run, where the page didn't open by itself:
  "If no page opens, open your web browser and go to any website."
- Back, the "Moving or new WiFi" lines are shorter than USER_FLOW's (same meaning, same order; founder decision
  2026-11-30). The card leaves out some of USER_FLOW's extra notes, such as "it's waiting for new WiFi" and what the
  FLASH long-press erases.

Updated 2026-11-30 to match USER_FLOW (decision 2026-11-30), so not card-only changes: the back's intro lists "update
your address"; the "No light" row adds "Held FLASH while plugging in?"; the double-blink row adds "Just moved or got a
new router?"; the phone moving line covers a router change and keeps "with the lid open"; the last-resort line keeps
"old WiFi still works". The Spanish back now has the same troubleshooting rows as the English back.

---

## FRONT: Set up your air sensor

**[ SETUP sticker here ]**

**1. Build (10 min, no tools)**
1. Plug the sensor's cable into the small adapter board. It only fits one way.
2. Connect the 4 wires, matching colors: **VCC → VIN** (red) · **GND → G** (black) · **TXD → D1** (blue) · **RXD → D2** (yellow).
   *(If the wires are already on the small board, only connect their free ends to the WiFi board. If your sensor came
   built, skip to step 2.)*
3. Put the parts in the box, USB cable through the hole. Leave the lid open.

**2. Connect it to your WiFi (3 min). Pick ONE:**

**With a computer (Chrome or Edge):** plug the USB cable into the computer → go to **<site>/setup** →
click **Connect my sensor** and follow the page.

**With a phone:** plug the sensor into a phone charger → point your camera at the **SETUP** sticker → tap **Join** →
a setup page opens. Pick your WiFi, type its password and your address, tap **Connect**.
If no page opens, open your web browser and go to any website.

**3. Done!** Close the lid. Put it outside about 6 feet (2 m) up, away from grills and smoke, and plug it in. A quick blink every few seconds means
it's working. Your readings: **<site>/s/<your sensor code>** (on the sticker).

*This is not a smoke alarm. It does not replace official warnings or evacuation orders.*

---

## BACK: Keep this card

**[ OWNER sticker here ]**

Scan the code to check on your sensor, see its readings, get a notice if it goes offline, update your address, or
delete your data.
Tap **Add to Home Screen** to keep it like an app. No account needed. **Keep this code private.**

**If something goes wrong**
- **No light:** try another charger or USB port. Held FLASH while plugging in? Unplug and plug in again.
- **Computer: nothing in the pop-up:** use the kit's USB cable (some cables only charge); close other programs.
- **Phone: setup page doesn't open:** in WiFi settings, pick the network on the SETUP sticker; then open your browser.
  Still nothing? Turn off mobile data for a minute.
- **Your WiFi isn't listed:** move closer to the router. If its name ends in "5G", pick the other one.
- **"That password didn't work":** retype it. Capital letters matter.
- **Light double-blinks later:** your WiFi or internet is down. It reconnects by itself. Just moved or got a new
  router? Unplug it, plug it back in, wait about 3 minutes, then scan the SETUP sticker.
- **Moving or new WiFi:**
  - Same router at the new place? It reconnects by itself. Just update your address at **<site>/my**.
  - Computer: plug the sensor into it and go to **<site>/setup**.
  - Phone: unplug it and plug it in again (at the new place, or at home after a router change) with the lid open.
    Wait about 3 minutes, until the light double-blinks. Then scan the SETUP sticker. The setup WiFi stays on
    15 minutes; missed it? Unplug and plug in again.
  - Last resort (same home, new WiFi, old WiFi still works, phone only): hold the board's FLASH button for 5 seconds
    while it's running, never while plugging in. The light blinks slowly. Then scan the SETUP sticker.
- **Lost this card:** plug the sensor into a computer, go to <site>/setup, and choose **Get a new owner code**.

---

## FRENTE: Configura tu sensor de aire (revisión pendiente)

**[ etiqueta SETUP aquí ]**

**1. Ármalo (10 min, sin herramientas)**
1. Conecta el cable del sensor a la placa adaptadora pequeña. Solo entra de una manera.
2. Conecta los 4 cables según los colores: **VCC → VIN** (rojo) · **GND → G** (negro) · **TXD → D1** (azul) · **RXD → D2** (amarillo).
   *(Si los cables ya están en la placa pequeña, conecta solo sus puntas libres a la placa WiFi. Si tu sensor llegó
   armado, ve al paso 2.)*
3. Pon las piezas en la caja, con el cable USB por el agujero. Deja la tapa abierta.

**2. Conéctalo a tu WiFi (3 min). Elige UNA opción:**

**Con una computadora (Chrome o Edge):** conecta el cable USB a la computadora → ve a **<site>/setup** →
haz clic en **Conectar mi sensor** y sigue la página.

**Con un teléfono:** conecta el sensor a un cargador → apunta la cámara a la etiqueta **SETUP** → toca **Unirse** →
se abre una página. Elige tu WiFi, escribe su contraseña y tu dirección, y toca **Conectar**.
Si no se abre ninguna página, abre tu navegador y entra a cualquier sitio web.

**3. ¡Listo!** Cierra la tapa. Ponlo afuera a unos 6 pies (2 m) de altura, lejos de parrillas y humo, y conéctalo. Un parpadeo corto cada pocos segundos significa que
funciona. Tus lecturas: **<site>/s/<código de tu sensor>** (en la etiqueta).

*Esto no es una alarma de humo. No reemplaza los avisos oficiales ni las órdenes de evacuación.*

## REVERSO: Guarda esta tarjeta

**[ etiqueta OWNER aquí ]**

Escanea el código para ver tu sensor y sus lecturas, recibir un aviso si se desconecta, actualizar tu dirección o
borrar tus datos. Toca **Agregar a pantalla de inicio** para tenerlo como una app. No necesitas cuenta.
**Mantén este código en privado.**

**Si algo sale mal**
- **No hay luz:** prueba otro cargador o puerto USB. ¿Mantuviste presionado FLASH al conectarlo? Desconéctalo y vuelve
  a conectarlo.
- **Computadora: no aparece nada en la ventana:** usa el cable USB del kit (algunos cables solo cargan); cierra otros
  programas.
- **Teléfono: no se abre la página:** en la configuración WiFi, elige la red de la etiqueta SETUP; luego abre tu
  navegador. ¿Sigue sin abrirse? Apaga los datos móviles por un minuto.
- **Tu WiFi no aparece:** acércate al router. Si su nombre termina en "5G", elige el otro.
- **"Esa contraseña no funcionó":** escríbela otra vez. Las mayúsculas importan.
- **Más tarde la luz parpadea dos veces:** tu WiFi o internet no funciona. Se vuelve a conectar solo. ¿Te acabas de
  mudar o cambiaste de router? Desconéctalo, vuelve a conectarlo, espera unos 3 minutos y escanea la etiqueta SETUP.
- **Si te mudas o cambias de WiFi:**
  - ¿El mismo router en el lugar nuevo? Se conecta solo. Solo actualiza tu dirección en **<site>/my**.
  - Computadora: conecta el sensor a la computadora y ve a **<site>/setup**.
  - Teléfono: desconéctalo y vuelve a conectarlo (en el lugar nuevo, o en casa después de cambiar de router) con la
    tapa abierta. Espera unos 3 minutos, hasta que la luz parpadee dos veces. Luego escanea la etiqueta SETUP. El WiFi
    de configuración queda encendido 15 minutos; ¿se te pasó? Desconéctalo y vuelve a conectarlo.
  - Último recurso (misma casa, WiFi nuevo, el WiFi anterior todavía funciona, solo teléfono): mantén presionado el
    botón FLASH de la placa por 5 segundos mientras funciona, nunca al conectarlo. La luz parpadea despacio. Luego
    escanea la etiqueta SETUP.
- **Perdiste esta tarjeta:** conecta el sensor a una computadora, ve a <site>/setup y elige **Obtener un código de
  dueño nuevo**.

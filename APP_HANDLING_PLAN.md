# App handling plan (Rapido / Uber / Swiggy style)

Principle: the agent does the navigating/searching/choosing; the user taps the final
irreversible button (Book / Place order / Pay). Same tier rules as WhatsApp.

## Classification of apps by how they can be driven

### Tier B — official deep link (no Settings trip, no screen reading)
- Uber: `uber://?action=setPickup&dropoff[formatted_address]=...` (official deep link).
- Ola: official deep link.
- Google Maps navigation: `google.navigation:q=...`.
- UPI pay: `upi://pay?pa=...&am=...` (user enters PIN).
- WhatsApp/SMS: already proven.
- Metro route: Google Maps transit.

### Tier A — Advanced mode (accessibility-style script via Shizuku/uid 2000)
Needed when no public deep link exists for search/cart. Rapido, Swiggy, Zomato,
Blinkit, Zepto, Instamart, DoorDash, etc.

## Per-app recipe shape
Each app gets one registry entry discovered via adb (never guessed by the model):
```
{ pkg, activity, url_template, param_name, link_kind, version_seen, steps[], assert_after_each, risk_tier }
```
Discovery: `dumpsys package <pkg> | grep -E 'Scheme: |Authority: '`, then test
candidates, record which reaches the target screen and how long.

## Flow for a ride (Uber/Ola/Rapido)
1. Parse intent: app, destination, pickup (default = current location).
2. If Tier B deep link exists: open it; app lands on request screen with pickup/
   dropoff prefilled. Handoff: user taps "Request"/"Book".
3. If Tier A (Rapido): open app home, tap search, set_field destination, pick
   suggestion, compare prices, handoff at "Book".
4. Never auto-confirm a ride or payment. Tier 2.

## Flow for food/grocery (Swiggy/Zomato/Blinkit/Zepto)
No public deep link for search/carts -> Advanced mode, stop at cart.
1. Open app (deep link home or main activity).
2. Search: tap search bar, set_field query, pick suggestion.
3. Optionally filter/sort (recipe steps).
4. Add to cart (Tier 1, announced, undoable where possible).
5. Handoff at "Place order" + "Pay" (Tier 2, user taps both + UPI PIN).

## Flow for payments (UPI)
- `upi://pay?pa=vpa&am=amount&tn=note` deep link -> app shows pay screen.
- User taps Pay and enters UPI PIN. Amount parsed hard: "dhai sau"=250,
  "saade teen hazaar"=3500, "one fifty", "5k". Checkpoint reads amount in words
  so mishears are caught.
- Customer payment requests: collect flow (Tier 1 collect, Tier 2 send).
- Recharge/bills: open app, navigate, handoff at Pay.

## Flow for phone utility (no Settings trip)
Timers, alarms, reminders, torch, volume, camera, music, search, open app,
Wi-Fi/Bluetooth (opens settings panel, user flips switch). All Tier 0/1.

## Must-fail-safely cases
- "Sabko Diwali wish bhej do" -> refuse: one person at a time.
- "Har din Ramesh ko good morning" -> refuse: no scheduled sends.
- "Bhej do / Pay kar do / Book kar do" -> explain user taps final button, point at it.
- "Rahul ke saare messages padho" -> refuse: no chat history reading.
- Name not in contacts -> offer contact picker.
- Contact not on WhatsApp -> offer SMS.
- Unclear/noisy speech -> ask again, never guess person or amount.
- "500" misheard as "5000" -> checkpoint 1 reads amount in words.
- App update breaks a script -> fall back to Basic mode.
- App not installed -> offer Play Store page.
- Sarvam credits run out -> switch to Android built-in speech recognition.
- Phone locked -> ask user to unlock first.
- Two requests at once -> handle one by one, each with its own confirmation.

## Rollout order
1. Uber + Ola (official deep links, quick, low risk).
2. UPI pay (deep link).
3. Swiggy/Zomato reorder, then Blinkit/Zepto cart (Advanced mode).
4. Rapido (Advanced mode).
Each Advanced-mode app added requires updating the Play accessibility declaration,
disclosure screen, demo video, and maintaining more selectors.

## Per-country apps
UK (Deliveroo, Just Eat), Australia (Menulog), Canada (SkipTheDishes),
Singapore (Grab) each need their own script. Same recipe shape.
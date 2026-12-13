# Checking the installed app on real phones

After a deploy that changes the installed app (issue #9). Use an Android phone with Chrome and an iPhone with Safari. On each, tick every line.

## Android (Chrome)

- [ ] Open https://spil.eltonevald.dk and log in. The Home page shows the "Install Møgspar" card with an **Install** button.
- [ ] Tap Install. The Møgspar icon (white spade with an M on teal) is on the home screen.
- [ ] Open it from the icon. It fills the screen with no address bar and is still logged in.
- [ ] Open a game from a link in a chat app (for example a game link sent to yourself). It opens in the installed app.
- [ ] Turn on flight mode, close the app completely, and open it again. It shows "No connection, retrying… You're still logged in." and not the login page.
- [ ] Turn flight mode off. Within a few seconds the Home page appears by itself.
- [ ] In a game as game master, turn on flight mode. The "No connection, retrying…" bar appears within about 10 s, and the round's buttons are greyed out and can't be tapped. Turn flight mode off: the bar goes and the buttons work.
- [ ] Turn the phone sideways on the Scores tab. The page rotates.

## iPhone (Safari)

- [ ] Open https://spil.eltonevald.dk and log in. The Home page shows the "Install Møgspar" card with the Share → Add to Home Screen steps.
- [ ] Follow them. The home screen shows the icon and the name "Møgspar".
- [ ] Open it from the icon. It fills the screen with no Safari bars. Log in once more (the installed app doesn't share Safari's login), and the install card isn't there.
- [ ] The same flight mode checks as on Android: opening with no connection stays logged in, and the bar and greyed-out buttons show in a game.
- [ ] On iOS 18.4 or later, the screen stays on during a game. On older iOS it dims as usual; that's expected.

## After the next deploy (both phones)

- [ ] With the installed app open, a deploy of a new version shows "New version available · Reload" within an hour, or at once when you switch back to the app. Nothing reloads by itself.
- [ ] Tap Reload. The app reloads and the bar is gone.

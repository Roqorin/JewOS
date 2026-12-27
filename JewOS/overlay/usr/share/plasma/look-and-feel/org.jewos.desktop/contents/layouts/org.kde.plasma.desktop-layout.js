var panel = new Panel
var panelScreen = panel.screen

// JewOS panel: bottom, 44 px on a 1080p screen, auto-fits 16:9 and 16:10.
panel.height = 2 * Math.floor(gridUnit * 2.5 / 2)
panel.alignment = "center"

var geo = screenGeometry(panelScreen);
if (geo.width / geo.height > 21 / 9) {
    panel.minimumLength = Math.ceil(geo.height * 21 / 9);
    panel.maximumLength = panel.minimumLength;
} else {
    panel.minimumLength = geo.width;
    panel.maximumLength = geo.width;
}

panel.addWidget("org.kde.plasma.kickoff")
panel.addWidget("org.kde.plasma.icontasks")
panel.addWidget("org.kde.plasma.marginsseparator")
panel.addWidget("org.kde.plasma.systemtray")
panel.addWidget("org.jewos.hebrewcal")
panel.addWidget("org.kde.plasma.digitalclock")
panel.addWidget("org.kde.plasma.showdesktop")

var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    desktopsArray[j].wallpaperPlugin = "org.kde.image";
}

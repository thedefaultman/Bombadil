import QtQuick

// How tall the card above the line may be on this screen, added up from the bar's column: six tenths of the
// screen, and less where what stands under it leaves less, as the recovery key card does on a short screen. Where
// even that is too little for a card, the key card steps out of the way until the card is closed.
QtObject {
    required property Item stack     // the bar's column, with its items as they stand
    required property Item picture   // the card's place in it, which takes what is left
    required property Item aside     // the recovery key card: `wanted` when it would be up, `fullHeight` what it takes
    required property int screenHeight
    property int least: 0            // with less room than this the card gets no smaller; 0 while there is no card
    readonly property real under: {  // everything else in the column, and the column's margins
        let h = 24
        for (let i = 0; i < stack.children.length; i++) {
            const c = stack.children[i]
            if (c !== picture && c !== aside && c.visible) h += c.implicitHeight + stack.spacing
        }
        return h
    }
    readonly property real beside: aside.wanted ? aside.fullHeight + stack.spacing : 0
    readonly property bool crowded: least > 0 && screenHeight - under - beside < least
    readonly property int most: Math.max(0, Math.min(Math.round(screenHeight * 0.6),
                                                     Math.floor(screenHeight - under - (crowded ? 0 : beside))))
}

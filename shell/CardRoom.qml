import QtQuick

// How tall the card above the line may be on this screen: six tenths of it, and for a list or a picture, which
// scroll, less where what stands under it leaves less, as the recovery key card does on a short screen. A card
// with a box in it keeps its height, and is given room for all six tenths from the start: its box grows as the
// person writes, and nothing may move under them. Where the two cannot both be there, the key card steps out of
// the way until the card is closed.
QtObject {
    required property Item stack     // the bar's column, with its items as they stand
    required property Item picture   // the card's place in it
    required property Item aside     // the recovery key card: `wanted` when it would be up, `fullHeight` what it takes
    required property int screenHeight
    property bool shrinks: true      // the card scrolls and can be given less; false for one with a box
    property real least: 0           // the least the card takes as things stand; 0 while there is none
    readonly property real under: {  // everything else in the column, and the column's margins
        let h = 24
        for (let i = 0; i < stack.children.length; i++) {
            const c = stack.children[i]
            if (c !== picture && c !== aside && c.visible) h += c.implicitHeight + stack.spacing
        }
        return h
    }
    readonly property real beside: aside.wanted ? aside.fullHeight + stack.spacing : 0
    readonly property int cap: Math.round(screenHeight * 0.6)
    readonly property bool crowded: least > 0 && screenHeight - under - beside < (shrinks ? least : Math.max(least, cap))
    readonly property int most: !shrinks ? cap
                                : Math.max(0, Math.min(cap, Math.floor(screenHeight - under - (crowded ? 0 : beside))))
}

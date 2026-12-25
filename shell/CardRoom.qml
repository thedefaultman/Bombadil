import QtQuick

// How tall the card above the line may be on this screen: six tenths of it, and for a list or a picture, which
// scroll, less where what stands under it leaves less, as the recovery key card does on a short screen. Where a
// list cannot be given enough, the key card steps out of the way until the list is closed.
//
// A card with a box in it keeps its height, and nothing may move under the person who writes in it: its box grows,
// and the line, a receipt or a notice come and go under it. So for one, whether the key card stays is settled by the
// screen alone: it does only where the card at its tallest, the key card and `spare` for all the rest fit.
QtObject {
    required property Item stack     // the bar's column, with its items as they stand
    required property Item picture   // the card's place in it
    required property Item aside     // the recovery key card: `wanted` when it would be up, `fullHeight` what it takes
    required property int screenHeight
    property bool shrinks: true      // the card scrolls and can be given less; false for one with a box
    property real least: 0           // the least the card takes as things stand; 0 while there is none
    readonly property int spare: 240                    // for the line, the chips and the pill under a card with a box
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
    readonly property bool crowded: least > 0
        && (shrinks ? screenHeight - under - beside < least
                    : screenHeight - spare - aside.fullHeight - stack.spacing < Math.max(least, cap))
    readonly property int most: !shrinks ? cap
                                : Math.max(0, Math.min(cap, Math.floor(screenHeight - under - (crowded ? 0 : beside))))
}

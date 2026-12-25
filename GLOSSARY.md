# fw16led

Animated effects for the Framework 16 LED Matrix input modules, drawn as one canvas across the panels.

## Hardware

**Panel**:
One physical LED Matrix input module, 9 columns by 34 rows. Panels sit left and right of the keyboard.
_Avoid_: module (reserved for code design), matrix, display

**Canvas**:
The single image spanning every panel, left to right.
_Avoid_: frame buffer, screen

## Effects

**Effect**:
One animation that can be run on the panels, chosen on the command line (rain, christmas, life, dash).
_Avoid_: mode, animation, program

## Dash

**Screen**:
One full-canvas view in the dash effect, such as the clock or the CPU monitor.
_Avoid_: page, view, panel

**Title card**:
A short screen showing the name of the screen that follows it.
_Avoid_: title screen, label, intro

**Rotation**:
The ordered list of screens the dash effect cycles through, together with the rules for what is on the panels at any moment: dwell time, title cards, alerts, notices and transitions.
_Avoid_: playlist, schedule, scheduler, carousel

**Alert**:
A condition (CPU too hot, battery low) that interrupts the rotation and holds its screen on the panels while it lasts.
_Avoid_: warning, alarm, notification

**Notice**:
A one-time showing of a screen outside its turn because something was reached (a limit nearly used up). Unlike an alert, it does not hold: the rotation resumes after the screen's normal dwell time.
_Avoid_: alert, notification, reminder

**Transition**:
The animated change from one screen or title card to the next.
_Avoid_: animation, effect

## Claude

**Limit**:
How much Claude use the subscription allows in one period. There are two: the 5-hour limit and the weekly limit.
_Avoid_: quota, session limit, rate limit

**Reset**:
The moment a limit's period ends and its usage returns to zero.
_Avoid_: refresh, renewal, expiry

## Settings

**Setting**:
A named value that changes how an effect or the panels behave, given on the command line or in the settings file.
_Avoid_: preference, parameter

**Settings file**:
The JSON file holding a user's settings.
_Avoid_: profile, configuration

**Reload**:
A running effect taking on a changed settings file.
_Avoid_: refresh, restart

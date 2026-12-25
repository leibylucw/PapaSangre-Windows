#import "PSGamepad.h"

#import <GameController/GameController.h>

#import "PSEvents.h"

@interface PSGamepad ()
@property (nonatomic, strong) GCController *controller;   // the one being read
@end

@implementation PSGamepad

- (void)start {
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(connected:)
                   name:GCControllerDidConnectNotification object:nil];
    [center addObserver:self selector:@selector(disconnected:)
                   name:GCControllerDidDisconnectNotification object:nil];
    [self pickController];
}

- (void)connected:(NSNotification *)note {
    [self pickController];
}

- (void)disconnected:(NSNotification *)note {
    if (note.object != self.controller) {
        return;
    }
    self.controller = nil;
    PSPost(@"pad", @"", 0);
    // Mid-step with a dead controller is no time to find out from a monster.
    PSPost(@"action", @"pause", 1);
    [self pickController];
}

- (void)pickController {
    if (self.controller) {
        return;
    }
    for (GCController *controller in GCController.controllers) {
        if (controller.extendedGamepad) {
            self.controller = controller;
            [self read:controller.extendedGamepad];
            PSPost(@"pad", controller.vendorName ?: @"controller", 1);
            return;
        }
    }
}

- (void)read:(GCExtendedGamepad *)pad {
    [self report:pad.buttonA as:@"a"];
    [self report:pad.buttonB as:@"b"];
    [self report:pad.buttonX as:@"x"];
    [self report:pad.buttonY as:@"y"];
    [self report:pad.buttonMenu as:@"start"];
    [self report:pad.buttonOptions as:@"back"];
    [self report:pad.leftShoulder as:@"leftshoulder"];
    [self report:pad.rightShoulder as:@"rightshoulder"];
    [self report:pad.leftTrigger as:@"lefttrigger"];
    [self report:pad.rightTrigger as:@"righttrigger"];
    [self report:pad.leftThumbstickButton as:@"leftstick"];
    [self report:pad.rightThumbstickButton as:@"rightstick"];
    [self report:pad.dpad.up as:@"dpup"];
    [self report:pad.dpad.down as:@"dpdown"];
    [self report:pad.dpad.left as:@"dpleft"];
    [self report:pad.dpad.right as:@"dpright"];
    pad.rightThumbstick.xAxis.valueChangedHandler =
        ^(GCControllerAxisInput *axis, float value) {
            PSPost(@"stick", @"rightx", value);
        };
}

- (void)report:(GCControllerButtonInput *)button as:(NSString *)name {
    // Some pads have no options button or stick clicks; a message to nil is fine.
    button.pressedChangedHandler =
        ^(GCControllerButtonInput *input, float value, BOOL pressed) {
            PSPost(@"button", name, pressed);
        };
}

@end

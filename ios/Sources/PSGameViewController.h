// The one screen: a bar of buttons, and below it either play or a menu.
#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

@interface PSMenuRow : NSObject
@property (nonatomic, copy) NSString *label;
@property (nonatomic) BOOL adjustable;
@property (nonatomic) BOOL enabled;
@end

@interface PSGameViewController : UIViewController

/// The only instance.
+ (instancetype)shared;

- (void)showMenu:(NSInteger)serial title:(NSString *)title
            rows:(NSArray<PSMenuRow *> *)rows index:(NSInteger)index;
/// The same menu, saying something else or on another row.
- (void)updateMenu:(NSInteger)serial rows:(NSArray<PSMenuRow *> *)rows
             index:(NSInteger)index;
- (void)hideMenu;

/// The game's thread is over, which should never happen.
- (void)gameEnded;

@end

NS_ASSUME_NONNULL_END

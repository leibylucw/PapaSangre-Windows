#import "PSGameViewController.h"

#import "PSEvents.h"
#import "PSSpeech.h"

@implementation PSMenuRow
@end

#pragma mark - Play

// One foot.  It lands when the thumb is lifted, as in the original.
@interface PSFootView : UIView
@property (nonatomic, copy) NSString *foot;
@end

@implementation PSFootView

- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    self.alpha = 0.5;
}

- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    self.alpha = 1;
    PSPostAt(@"foot", self.foot, 1, touches.anyObject.timestamp);
}

- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    self.alpha = 1;
}

@end

// The feet along the bottom, and above them the space you drag across to turn.
//
// To VoiceOver this is a single area that passes touches straight through, so
// both thumbs and a drag work together without turning VoiceOver off, which is
// what the original had to ask for.
@interface PSPlayView : UIView
@end

@implementation PSPlayView {
    UIView *_turning;
    CGFloat _movementOnLastFrame;
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        _turning = [UIView new];
        PSFootView *left = [self foot:@"L" named:@"Left foot"];
        PSFootView *right = [self foot:@"R" named:@"Right foot"];
        for (UIView *view in @[_turning, left, right]) {
            view.translatesAutoresizingMaskIntoConstraints = NO;
            [self addSubview:view];
        }
        [NSLayoutConstraint activateConstraints:@[
            [_turning.topAnchor constraintEqualToAnchor:self.topAnchor],
            [_turning.leadingAnchor constraintEqualToAnchor:self.leadingAnchor],
            [_turning.trailingAnchor constraintEqualToAnchor:self.trailingAnchor],
            [_turning.heightAnchor constraintEqualToAnchor:self.heightAnchor multiplier:0.55],
            [left.topAnchor constraintEqualToAnchor:_turning.bottomAnchor],
            [left.bottomAnchor constraintEqualToAnchor:self.bottomAnchor],
            // Left is your left whichever way the language runs.
            [left.leftAnchor constraintEqualToAnchor:self.leftAnchor],
            [left.rightAnchor constraintEqualToAnchor:self.centerXAnchor constant:-1],
            [right.topAnchor constraintEqualToAnchor:left.topAnchor],
            [right.bottomAnchor constraintEqualToAnchor:left.bottomAnchor],
            [right.leftAnchor constraintEqualToAnchor:self.centerXAnchor constant:1],
            [right.rightAnchor constraintEqualToAnchor:self.rightAnchor],
        ]];

        UIPanGestureRecognizer *pan =
            [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(swiped:)];
        pan.maximumNumberOfTouches = 1;
        UITapGestureRecognizer *triple =
            [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(tripleTapped)];
        triple.numberOfTapsRequired = 3;
        UITapGestureRecognizer *twice =
            [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(doubleTapped)];
        twice.numberOfTapsRequired = 2;
        [twice requireGestureRecognizerToFail:triple];
        for (UIGestureRecognizer *gesture in @[pan, triple, twice]) {
            [_turning addGestureRecognizer:gesture];
        }

        self.isAccessibilityElement = YES;
        self.accessibilityLabel = @"Play area";
        self.accessibilityTraits = UIAccessibilityTraitAllowsDirectInteraction;
        if (@available(iOS 17.0, *)) {
            // Or VoiceOver would say "Play area" over every footstep.
            self.accessibilityDirectTouchOptions = UIAccessibilityDirectTouchOptionSilentOnTouch;
        }
    }
    return self;
}

- (PSFootView *)foot:(NSString *)foot named:(NSString *)name {
    PSFootView *view = [PSFootView new];
    view.foot = foot;
    view.backgroundColor = [UIColor colorWithRed:0.35 green:0 blue:0 alpha:1];
    UILabel *label = [UILabel new];
    label.text = name;
    label.textColor = UIColor.whiteColor;
    label.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    label.translatesAutoresizingMaskIntoConstraints = NO;
    [view addSubview:label];
    [NSLayoutConstraint activateConstraints:@[
        [label.centerXAnchor constraintEqualToAnchor:view.centerXAnchor],
        [label.centerYAnchor constraintEqualToAnchor:view.centerYAnchor],
    ]];
    return view;
}

// -[PGEStepsAndSwipeViewController swipeDetected], up to the arithmetic, which
// is in ios_source.py: this reports what share of the width was crossed.
- (void)swiped:(UIPanGestureRecognizer *)pan {
    if (pan.state == UIGestureRecognizerStateBegan) {
        _movementOnLastFrame = 0;
    }
    CGFloat width = self.bounds.size.width;
    CGFloat movement = [pan translationInView:self].x;
    if (width > 0 && movement != _movementOnLastFrame) {
        PSPost(@"swipe", @"", (movement - _movementOnLastFrame) / width);
    }
    _movementOnLastFrame = movement;
}

- (void)doubleTapped {
    PSPost(@"action", @"skip", 1);
}

- (void)tripleTapped {
    PSPost(@"action", @"pause", 1);
}

@end

#pragma mark - Menus

@interface PSMenuCell : UITableViewCell
@property (nonatomic, strong) PSMenuRow *row;
@property (nonatomic, copy) void (^adjust)(NSString *kind);
@end

@implementation PSMenuCell {
    UIStepper *_stepper;
}

- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)identifier {
    self = [super initWithStyle:style reuseIdentifier:identifier];
    if (self) {
        self.backgroundColor = UIColor.blackColor;
        self.textLabel.numberOfLines = 0;
        self.textLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
        self.textLabel.adjustsFontForContentSizeCategory = YES;
        self.isAccessibilityElement = YES;
        // The stepper only says which way it was pressed; the game keeps the
        // value, and its range.
        _stepper = [UIStepper new];
        _stepper.minimumValue = -1;
        _stepper.maximumValue = 1;
        _stepper.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
        [_stepper addTarget:self action:@selector(stepped)
           forControlEvents:UIControlEventValueChanged];
    }
    return self;
}

- (void)setRow:(PSMenuRow *)row {
    _row = row;
    self.textLabel.text = row.label;
    self.textLabel.textColor = row.enabled ? UIColor.whiteColor : UIColor.lightGrayColor;
    self.accessoryView = row.adjustable ? _stepper : nil;
    self.selectionStyle = row.adjustable ? UITableViewCellSelectionStyleNone
                                         : UITableViewCellSelectionStyleDefault;
}

- (void)stepped {
    double way = _stepper.value;
    _stepper.value = 0;
    if (way != 0) {
        self.adjust(way > 0 ? @"more" : @"less");
    }
}

- (NSString *)accessibilityLabel {
    return self.row.label;
}

- (UIAccessibilityTraits)accessibilityTraits {
    if (self.row.adjustable) {
        return UIAccessibilityTraitAdjustable;
    }
    // A locked level says so in its own words, the original's.
    return UIAccessibilityTraitButton;
}

- (void)accessibilityIncrement {
    self.adjust(@"more");
}

- (void)accessibilityDecrement {
    self.adjust(@"less");
}

@end

#pragma mark - The screen

@interface PSGameViewController () <UITableViewDataSource, UITableViewDelegate>
@end

@implementation PSGameViewController {
    UIButton *_pause;
    UIButton *_skip;
    PSPlayView *_play;
    UIStackView *_menu;
    UILabel *_menuTitle;
    UITableView *_table;
    NSArray<PSMenuRow *> *_rows;
    NSInteger _serial;
    NSInteger _index;
}

+ (instancetype)shared {
    static PSGameViewController *shared;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ shared = [PSGameViewController new]; });
    return shared;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.blackColor;

    _pause = [self button:@"Pause" says:@"Pause" action:@"pause"];
    _skip = [self button:@"Skip" says:@"Skip narration" action:@"skip"];
    UIStackView *bar = [[UIStackView alloc] initWithArrangedSubviews:@[
        _pause, _skip,
        [self button:@"Timer" says:@"Start or stop the timer" action:@"timer_toggle"],
        [self button:@"Time" says:@"Say the timer" action:@"timer_read"],
    ]];
    bar.distribution = UIStackViewDistributionFillEqually;

    _play = [PSPlayView new];

    _menuTitle = [UILabel new];
    _menuTitle.textColor = UIColor.whiteColor;
    _menuTitle.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle1];
    _menuTitle.adjustsFontForContentSizeCategory = YES;
    _menuTitle.numberOfLines = 0;
    _menuTitle.textAlignment = NSTextAlignmentCenter;
    _menuTitle.accessibilityTraits = UIAccessibilityTraitHeader;
    _table = [UITableView new];
    _table.backgroundColor = UIColor.blackColor;
    _table.dataSource = self;
    _table.delegate = self;
    [_table registerClass:[PSMenuCell class] forCellReuseIdentifier:@"row"];
    [_menuTitle setContentHuggingPriority:UILayoutPriorityRequired
                                  forAxis:UILayoutConstraintAxisVertical];
    _menu = [[UIStackView alloc] initWithArrangedSubviews:@[_menuTitle, _table]];
    _menu.axis = UILayoutConstraintAxisVertical;
    _menu.spacing = 8;
    _menu.hidden = YES;

    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    for (UIView *view in @[bar, _play, _menu]) {
        view.translatesAutoresizingMaskIntoConstraints = NO;
        [self.view addSubview:view];
    }
    [NSLayoutConstraint activateConstraints:@[
        [bar.topAnchor constraintEqualToAnchor:safe.topAnchor],
        [bar.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [bar.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [bar.heightAnchor constraintGreaterThanOrEqualToConstant:56],
        [_play.topAnchor constraintEqualToAnchor:bar.bottomAnchor],
        [_play.leadingAnchor constraintEqualToAnchor:self.view.leadingAnchor],
        [_play.trailingAnchor constraintEqualToAnchor:self.view.trailingAnchor],
        [_play.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],
        [_menu.topAnchor constraintEqualToAnchor:bar.bottomAnchor],
        [_menu.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_menu.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [_menu.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],
    ]];
}

- (UIButton *)button:(NSString *)title says:(NSString *)label action:(NSString *)action {
    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    [button setTitle:title forState:UIControlStateNormal];
    [button setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    button.titleLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    button.accessibilityLabel = label;
    [button addAction:[UIAction actionWithHandler:^(UIAction *_) {
        PSPost(@"action", action, 1);
    }] forControlEvents:UIControlEventTouchUpInside];
    return button;
}

- (UIStatusBarStyle)preferredStatusBarStyle {
    return UIStatusBarStyleLightContent;
}

// A thumb on a foot must not open the app switcher.
- (UIRectEdge)preferredScreenEdgesDeferringSystemGestures {
    return UIRectEdgeAll;
}

#pragma mark VoiceOver gestures

// A two-finger double tap, wherever VoiceOver is.
- (BOOL)accessibilityPerformMagicTap {
    PSPost(@"action", _menu.hidden ? @"pause" : @"cancel", 1);
    return YES;
}

// A two-finger scrub: back.
- (BOOL)accessibilityPerformEscape {
    PSPost(@"action", _menu.hidden ? @"pause" : @"cancel", 1);
    return YES;
}

#pragma mark Menus

- (void)showMenu:(NSInteger)serial title:(NSString *)title
            rows:(NSArray<PSMenuRow *> *)rows index:(NSInteger)index {
    [self loadViewIfNeeded];
    _serial = serial;
    _rows = rows;
    _index = index;
    _menuTitle.text = title;
    [_table reloadData];
    [_table setContentOffset:CGPointZero animated:NO];
    _menu.hidden = NO;
    _play.hidden = YES;
    _pause.hidden = YES;
    _skip.hidden = YES;
    PSScreenChanged(_menuTitle);
}

- (void)updateMenu:(NSInteger)serial rows:(NSArray<PSMenuRow *> *)rows
             index:(NSInteger)index {
    if (serial != _serial) {
        return;
    }
    BOOL sameLength = rows.count == _rows.count;
    _rows = rows;
    if (sameLength) {
        // Not reloadData: that would take VoiceOver off the row it is on.
        for (PSMenuCell *cell in _table.visibleCells) {
            NSIndexPath *path = [_table indexPathForCell:cell];
            if (path) {
                cell.row = rows[path.row];
            }
        }
    } else {
        [_table reloadData];
    }
    if (index != _index && index < (NSInteger)rows.count) {
        // Moved with a controller: show where to.
        _index = index;
        [_table selectRowAtIndexPath:[NSIndexPath indexPathForRow:index inSection:0]
                            animated:NO scrollPosition:UITableViewScrollPositionMiddle];
    }
}

- (void)hideMenu {
    _menu.hidden = YES;
    _play.hidden = NO;
    _pause.hidden = NO;
    _skip.hidden = NO;
    PSScreenChanged(_play);
}

- (void)gameEnded {
    PSMenuRow *row = [PSMenuRow new];
    row.label = @"Close the app and open it again. If it keeps happening, the "
                @"details are in crash.log, in the Files app under Papa Sangre.";
    row.enabled = YES;
    [self showMenu:-1 title:@"The game stopped" rows:@[row] index:0];
}

- (void)touched:(NSString *)kind row:(NSInteger)row {
    // Remembered here too, or the update that follows would select the row.
    _index = row;
    PSPost(kind, [NSString stringWithFormat:@"%ld", (long)_serial], row);
}

- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    return _rows.count;
}

- (UITableViewCell *)tableView:(UITableView *)table
         cellForRowAtIndexPath:(NSIndexPath *)path {
    PSMenuCell *cell = [table dequeueReusableCellWithIdentifier:@"row" forIndexPath:path];
    cell.row = _rows[path.row];
    NSInteger row = path.row;
    __weak typeof(self) weakSelf = self;
    cell.adjust = ^(NSString *kind) { [weakSelf touched:kind row:row]; };
    return cell;
}

- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:YES];
    [self touched:@"row" row:path.row];
}

@end

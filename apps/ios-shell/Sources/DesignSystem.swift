import SwiftUI

// ==================== 视觉令牌 ====================
// 全 App 只从这里取色值/圆角/字号，页面里不再散落色值字面量。
// 深浅色各一套画布与描边，保证「半透明面不叠半透明面」的层次规则。
enum AppTheme {
    static let accent = Color(red: 0.04, green: 0.52, blue: 1.0)
    static let success = Color(red: 0.19, green: 0.78, blue: 0.42)
    static let warning = Color(red: 1.0, green: 0.62, blue: 0.12)
    static let danger = Color(red: 1.0, green: 0.27, blue: 0.31)
    static let violet = Color(red: 0.45, green: 0.36, blue: 0.95)

    static let corner: CGFloat = 22
    static let cornerInner: CGFloat = 15

    static func canvasColors(_ scheme: ColorScheme) -> [Color] {
        scheme == .light
            ? [Color(red: 0.94, green: 0.96, blue: 1.0), Color(red: 0.98, green: 0.98, blue: 1.0)]
            : [Color(red: 0.035, green: 0.04, blue: 0.07), Color(red: 0.09, green: 0.10, blue: 0.14)]
    }

    // 数字统一用 rounded 字面，配合 monospacedDigit 保证跳动不抖
    static func number(_ size: CGFloat, weight: Font.Weight = .semibold) -> Font {
        .system(size: size, weight: weight, design: .rounded)
    }
}

// ==================== 画布（环境柔光） ====================

struct AppCanvas: View {
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let light = scheme == .light
        // GeometryReader 只吃父级给的尺寸：柔光圆再大也不会把根视图撑宽
        GeometryReader { geo in
            let w = geo.size.width
            ZStack {
                LinearGradient(colors: AppTheme.canvasColors(scheme),
                               startPoint: .topLeading, endPoint: .bottomTrailing)
                glow(AppTheme.accent.opacity(light ? 0.14 : 0.26), w * 1.35)
                    .position(x: w * 0.18, y: geo.size.height * 0.10)
                glow(AppTheme.violet.opacity(light ? 0.10 : 0.18), w * 1.15)
                    .position(x: w * 0.95, y: geo.size.height * 0.26)
                glow(AppTheme.success.opacity(light ? 0.07 : 0.10), w)
                    .position(x: w * 0.22, y: geo.size.height * 0.88)
            }
            .frame(width: geo.size.width, height: geo.size.height)
            .clipped()
        }
        .ignoresSafeArea()
    }

    private func glow(_ color: Color, _ size: CGFloat) -> some View {
        Circle()
            .fill(RadialGradient(colors: [color, .clear],
                                 center: .center, startRadius: 0, endRadius: size / 2))
            .frame(width: size, height: size)
            .allowsHitTesting(false)
    }
}

// ==================== 面板 ====================

// 玻璃面板 = regularMaterial 底 + 受光渐变 + 顶部亮边 + 柔性投影。
// 部署目标 iOS 17，不用 glassEffect（26+），此组合在 17/18/26 上观感一致。
private struct GlassPanel: ViewModifier {
    var radius: CGFloat
    var elevated: Bool
    @Environment(\.colorScheme) private var scheme

    func body(content: Content) -> some View {
        let light = scheme == .light
        content
            .background {
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .fill(.regularMaterial)
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .fill(LinearGradient(
                        colors: light
                            ? [.white.opacity(0.50), .white.opacity(0.10)]
                            : [.white.opacity(0.09), .white.opacity(0.02)],
                        startPoint: .top, endPoint: .bottom))
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .strokeBorder(LinearGradient(
                        colors: light
                            ? [.white.opacity(0.90), .white.opacity(0.18)]
                            : [.white.opacity(0.22), .white.opacity(0.05)],
                        startPoint: .top, endPoint: .bottom), lineWidth: 1)
            }
            .shadow(color: .black.opacity(light ? 0.07 : 0.30),
                    radius: elevated ? 18 : 8, y: elevated ? 9 : 4)
    }
}

// 内嵌面：单色弱底，不进材质，避免半透明叠半透明
private struct InsetPanel: ViewModifier {
    var radius: CGFloat
    @Environment(\.colorScheme) private var scheme

    func body(content: Content) -> some View {
        let dark = scheme == .dark
        content
            .background(dark ? Color.white.opacity(0.055) : Color.black.opacity(0.038),
                        in: RoundedRectangle(cornerRadius: radius, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: radius, style: .continuous)
                .strokeBorder(dark ? .white.opacity(0.06) : .black.opacity(0.04), lineWidth: 1))
    }
}

// 顶栏控件胶囊：比面板更轻，避免一排大玻璃块压住内容
private struct ChromeCapsule: ViewModifier {
    @Environment(\.colorScheme) private var scheme

    func body(content: Content) -> some View {
        content
            .background(.ultraThinMaterial, in: Capsule())
            .overlay(Capsule().strokeBorder(
                .white.opacity(scheme == .dark ? 0.16 : 0.70), lineWidth: 1))
            .shadow(color: .black.opacity(scheme == .dark ? 0.28 : 0.06), radius: 10, y: 4)
    }
}

extension View {
    func glass(radius: CGFloat = 20, elevated: Bool = true) -> some View {
        modifier(GlassPanel(radius: radius, elevated: elevated))
    }

    func panel(radius: CGFloat = AppTheme.corner, elevated: Bool = true) -> some View {
        modifier(GlassPanel(radius: radius, elevated: elevated))
    }

    func insetPanel(radius: CGFloat = AppTheme.cornerInner) -> some View {
        modifier(InsetPanel(radius: radius))
    }

    func chromeCapsule() -> some View {
        modifier(ChromeCapsule())
    }
}

// ==================== 小部件 ====================

// 小标题：全大写 + 字距，用于卡片内部分区
struct Eyebrow: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.caption2.weight(.semibold))
            .tracking(1.1)
            .foregroundStyle(.secondary)
    }
}

struct SoftDivider: View {
    var body: some View {
        Rectangle()
            .fill(LinearGradient(
                colors: [.clear, Color.primary.opacity(0.10), .clear],
                startPoint: .leading, endPoint: .trailing))
            .frame(height: 1)
    }
}

// 指标块：标签 + 大数字 + 单位 + 一行注释
struct MetricTile: View {
    let label: String
    let value: String
    var unit: String? = nil
    var hint: String? = nil
    var tint: Color = AppTheme.accent

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack(spacing: 6) {
                Circle()
                    .fill(tint)
                    .frame(width: 6, height: 6)
                Text(label)
                    .font(.caption2.weight(.semibold))
                    .tracking(0.6)
                    .foregroundStyle(.secondary)
            }
            HStack(alignment: .firstTextBaseline, spacing: 3) {
                Text(value)
                    .font(AppTheme.number(23))
                    .monospacedDigit()
                    .contentTransition(.numericText())
                if let unit {
                    Text(unit)
                        .font(.caption2.weight(.medium))
                        .foregroundStyle(.tertiary)
                }
            }
            if let hint {
                Text(hint)
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
                    .lineLimit(1)
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .insetPanel()
    }
}

// 分数环：trim 进度 + 角向渐变 + 数字滚动
struct ScoreDial: View {
    var score: Int
    var caption: String = "设备分"
    var size: CGFloat = 220
    var lineWidth: CGFloat = 16

    private var ratio: CGFloat { CGFloat(max(0, min(100, score))) / 100 }

    var body: some View {
        ZStack {
            Circle()
                .stroke(Color.primary.opacity(0.075), lineWidth: lineWidth)
            Circle()
                .trim(from: 0, to: ratio)
                .stroke(AngularGradient(colors: tint, center: .center),
                        style: StrokeStyle(lineWidth: lineWidth, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .shadow(color: tint.first?.opacity(0.30) ?? .clear, radius: 12, y: 3)
            VStack(spacing: 2) {
                Text("\(score)")
                    .font(AppTheme.number(size * 0.31, weight: .bold))
                    .monospacedDigit()
                    .contentTransition(.numericText())
                Text(caption)
                    .font(.caption2.weight(.semibold))
                    .tracking(1.4)
                    .foregroundStyle(.secondary)
            }
        }
        .frame(width: size, height: size)
        .animation(.easeOut(duration: 0.22), value: score)
    }

    // 四档阈值与 BenchmarkTier 对齐（80/60/40）
    private var tint: [Color] {
        switch score {
        case 80...: return [AppTheme.success, Color(red: 0.30, green: 0.90, blue: 0.76), AppTheme.accent]
        case 60..<80: return [AppTheme.accent, Color(red: 0.26, green: 0.78, blue: 1.0), AppTheme.success]
        case 40..<60: return [AppTheme.warning, Color(red: 1.0, green: 0.82, blue: 0.36), AppTheme.success]
        default: return [AppTheme.danger, AppTheme.warning, Color(red: 1.0, green: 0.82, blue: 0.36)]
        }
    }
}

// ==================== 按钮 ====================

struct PrimaryActionButtonStyle: ButtonStyle {
    var tint: Color = AppTheme.accent
    var compact = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(compact ? .subheadline.weight(.semibold) : .headline)
            .foregroundStyle(.white)
            .padding(.horizontal, compact ? 14 : 18)
            .padding(.vertical, compact ? 8 : 14)
            .background(
                LinearGradient(colors: [tint.opacity(0.88), tint],
                               startPoint: .top, endPoint: .bottom),
                in: RoundedRectangle(cornerRadius: compact ? 14 : 17, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: compact ? 14 : 17, style: .continuous)
                .strokeBorder(.white.opacity(0.26), lineWidth: 1))
            .shadow(color: tint.opacity(0.30), radius: compact ? 8 : 14, y: compact ? 3 : 7)
            .opacity(configuration.isPressed ? 0.86 : 1)
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
    }
}

// 次要按钮：玻璃胶囊，和主按钮同尺寸但无填充色
struct SecondaryActionButtonStyle: ButtonStyle {
    var compact = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(compact ? .subheadline.weight(.semibold) : .headline)
            .foregroundStyle(.primary)
            .padding(.horizontal, compact ? 14 : 18)
            .padding(.vertical, compact ? 8 : 14)
            .background(.ultraThinMaterial,
                        in: RoundedRectangle(cornerRadius: compact ? 14 : 17, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: compact ? 14 : 17, style: .continuous)
                .strokeBorder(.white.opacity(0.45), lineWidth: 1))
            .opacity(configuration.isPressed ? 0.8 : 1)
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
    }
}

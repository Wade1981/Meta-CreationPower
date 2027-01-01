package com.elr.dns.service.geo;

import java.util.Map;

/**
 * 地域（region）与大区（area）的规范化与映射。
 *
 * <p><b>命名规范：</b></p>
 * <ul>
 *   <li>region：{@code <国家>-<省/州>}，如 {@code CN-FJ}、{@code CN-GD}、{@code US-CA}；</li>
 *   <li>area：{@code <国家>-<大区>}，如 {@code CN-EAST}、{@code CN-SOUTH}；</li>
 *   <li>{@code default}：表示「未指定地域」，<b>不参与 L1 / L2 匹配</b>，只在 L3 兜底中参与。</li>
 * </ul>
 *
 * <p><b>为什么用静态行政区划表而不是“地域聚类”：</b>省级到大区是稳定常识，
 * 固化后行为可解释、可单测、可预测。引入聚类算法会让「为什么这个用户被调度到那个节点」
 * 变成无法回答的问题——就近调度的可解释性比“聪明”更重要。</p>
 *
 * <p><b>重要：</b>L1 / L2 真正生效的前提是各 {@code elr-nginx} 节点声明了正确的
 * {@code register.region}。若全部为 {@code default}，本类会返回 {@code null}，
 * 调度自动退化为全局加权轮询——即引入本能力之前的行为。</p>
 */
public final class RegionMapping {

    /** 未指定地域的占位值。 */
    public static final String DEFAULT_REGION = "default";

    /** 中国省级行政区代码 -> 大区。 */
    private static final Map<String, String> CN_AREA = Map.ofEntries(
            // 华东
            Map.entry("SH", "CN-EAST"), Map.entry("JS", "CN-EAST"), Map.entry("ZJ", "CN-EAST"),
            Map.entry("AH", "CN-EAST"), Map.entry("FJ", "CN-EAST"), Map.entry("JX", "CN-EAST"),
            Map.entry("SD", "CN-EAST"),
            // 华北
            Map.entry("BJ", "CN-NORTH"), Map.entry("TJ", "CN-NORTH"), Map.entry("HE", "CN-NORTH"),
            Map.entry("SX", "CN-NORTH"), Map.entry("NM", "CN-NORTH"),
            // 华南
            Map.entry("GD", "CN-SOUTH"), Map.entry("GX", "CN-SOUTH"), Map.entry("HI", "CN-SOUTH"),
            // 华中
            Map.entry("HA", "CN-CENTRAL"), Map.entry("HB", "CN-CENTRAL"), Map.entry("HN", "CN-CENTRAL"),
            // 西南
            Map.entry("CQ", "CN-SOUTHWEST"), Map.entry("SC", "CN-SOUTHWEST"), Map.entry("GZ", "CN-SOUTHWEST"),
            Map.entry("YN", "CN-SOUTHWEST"), Map.entry("XZ", "CN-SOUTHWEST"),
            // 西北
            Map.entry("SN", "CN-NORTHWEST"), Map.entry("GS", "CN-NORTHWEST"), Map.entry("QH", "CN-NORTHWEST"),
            Map.entry("NX", "CN-NORTHWEST"), Map.entry("XJ", "CN-NORTHWEST"),
            // 东北
            Map.entry("LN", "CN-NORTHEAST"), Map.entry("JL", "CN-NORTHEAST"), Map.entry("HL", "CN-NORTHEAST"),
            // 港澳台
            Map.entry("HK", "CN-HMT"), Map.entry("MO", "CN-HMT"), Map.entry("TW", "CN-HMT"));

    /**
     * 规范化：去空白、转大写。
     *
     * @return 规范化后的值；空输入或空串返回 {@code null}
     */
    public static String normalize(String region) {
        if (region == null) {
            return null;
        }
        String trimmed = region.trim();
        return trimmed.isEmpty() ? null : trimmed.toUpperCase();
    }

    /** 是否为「未指定地域」。 */
    public static boolean isDefault(String region) {
        String normalized = normalize(region);
        return normalized == null || DEFAULT_REGION.equalsIgnoreCase(normalized);
    }

    /**
     * 两个地域是否等价（忽略大小写，且双方都必须是有意义的地域）。
     *
     * <p>任一为空或为 {@code default} 时返回 {@code false}——「未指定」不等于「同地域」，
     * 否则所有未声明地域的实例都会被判定为同地域，就近调度直接失效。</p>
     */
    public static boolean sameRegion(String left, String right) {
        String a = normalize(left);
        String b = normalize(right);
        if (a == null || b == null || isDefault(a) || isDefault(b)) {
            return false;
        }
        return a.equals(b);
    }

    /**
     * 推导地域所属大区。
     *
     * <p>规则：</p>
     * <ol>
     *   <li>未指定地域 -> {@code null}（不参与 L2 匹配）；</li>
     *   <li>{@code CN-<已收录省份>} -> 对应大区，如 {@code CN-FJ} -> {@code CN-EAST}；</li>
     *   <li>{@code CN-<未知省份>} -> {@code CN}（同国家视为同一大区，比“不匹配”更宽松）；</li>
     *   <li>其他国家 -> 国家代码本身，如 {@code US-CA} -> {@code US}；</li>
     *   <li>省略国家码（如 {@code FJ}）-> 按中国省级代码处理。</li>
     * </ol>
     */
    public static String areaOf(String region) {
        String normalized = normalize(region);
        if (normalized == null || DEFAULT_REGION.equalsIgnoreCase(normalized)) {
            return null;
        }
        int dash = normalized.indexOf('-');
        String country = dash > 0 ? normalized.substring(0, dash) : "CN";
        String province = dash > 0 ? normalized.substring(dash + 1) : normalized;
        if (!"CN".equals(country)) {
            return country;
        }
        if (province.isEmpty()) {
            return "CN";
        }
        return CN_AREA.getOrDefault(province, "CN");
    }

    private RegionMapping() {
    }
}

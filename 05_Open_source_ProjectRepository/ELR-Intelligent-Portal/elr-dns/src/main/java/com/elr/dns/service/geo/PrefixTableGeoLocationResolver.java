package com.elr.dns.service.geo;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ClassPathResource;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;

/**
 * 基于 IP 前缀表的地域解析（默认实现，<b>零依赖</b>）。
 *
 * <p><b>数据结构与算法：</b>把 (起始地址, 结束地址) 区间表加载成两个等长 {@code long[]}，
 * 按起始地址升序排列，查找时做一次二分。条目数与内存占用线性：10 万条区间约 3 MB，
 * 单次查找 O(log n) 且无任何分配，可安全放在解析热路径上。</p>
 *
 * <p><b>数据文件格式</b>（CSV，支持 {@code #} 注释与空行）：</p>
 * <pre>
 *   # 区间形式：起始IP,结束IP,region[,area]
 *   1.0.1.0,1.0.3.255,CN-FJ
 *   1.0.8.0,1.0.15.255,CN-GD,CN-SOUTH
 *
 *   # CIDR 形式：网段,region[,area]
 *   8.8.8.0/24,US-CA
 *   114.80.0.0/12,CN-SH
 * </pre>
 *
 * <p>{@code area} 列可省略：省略时按 {@link RegionMapping#areaOf(String)} 自动推导，
 * 因此绝大多数数据只需填 {@code 网段,地域} 两列。</p>
 *
 * <p><b>核心安全性质：数据缺失不阻断启动，也不产生错误结果。</b>
 * 文件不存在、为空、或全部行解析失败时，{@link #lookup} 一律返回 {@code null}，
 * 调度自动退化为全局加权轮询。<b>这是「今天先上线空表、明天再补数据」得以成立的前提。</b></p>
 *
 * <p><b>热加载：</b>表对象是不可变的，{@link #reload()} 加载完成后以一次引用赋值整体替换，
 * 因此读路径无锁、不会读到半个表。</p>
 */
public class PrefixTableGeoLocationResolver implements GeoLocationResolver {

    public static final String MODE = "prefix-table";

    private static final Logger log = LoggerFactory.getLogger(PrefixTableGeoLocationResolver.class);

    /** 数据源位置：文件路径，或 {@code classpath:} 前缀的资源。 */
    private final String location;

    /** 当前生效的表。整体替换，读路径无锁。 */
    private volatile Table table = Table.EMPTY;

    private volatile long loadedAtEpochMs;
    private volatile int skippedLines;

    public PrefixTableGeoLocationResolver(String location) {
        this.location = location;
    }

    /**
     * 从数据源载入前缀表并原子替换当前表。
     *
     * @return 成功载入（即使条目数为 0）返回 {@code true}；数据源不可读返回 {@code false}
     */
    public boolean load() {
        List<Entry> entries = new ArrayList<>();
        int skipped = 0;

        try (InputStream input = openStream()) {
            if (input == null) {
                table = Table.EMPTY;
                loadedAtEpochMs = System.currentTimeMillis();
                skippedLines = 0;
                log.warn("地域前缀表不可读，就近调度将退化为全局加权轮询: location={}。"
                        + "请参见 docs 中的《ELR-DNS 智能调度落地方案》生成数据文件。", location);
                return false;
            }
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8))) {
                String line;
                int lineNo = 0;
                while ((line = reader.readLine()) != null) {
                    lineNo++;
                    Entry entry = parseLine(line);
                    if (entry == null) {
                        // 注释行与空行不算异常，只有「看起来有内容却解析失败」才计数
                        if (!isBlankOrComment(line)) {
                            skipped++;
                        }
                        continue;
                    }
                    entries.add(entry);
                }
            }
        } catch (IOException e) {
            log.warn("载入地域前缀表失败，就近调度将退化为全局加权轮询: location={}, cause={}",
                    location, e.getMessage());
            table = Table.EMPTY;
            loadedAtEpochMs = System.currentTimeMillis();
            skippedLines = 0;
            return false;
        }

        // 按起始地址排序，使其可以进行二分查找
        entries.sort(Comparator.comparingLong(Entry::start));

        long[] starts = new long[entries.size()];
        long[] ends = new long[entries.size()];
        String[] regions = new String[entries.size()];
        String[] areas = new String[entries.size()];
        for (int i = 0; i < entries.size(); i++) {
            Entry entry = entries.get(i);
            starts[i] = entry.start();
            ends[i] = entry.end();
            regions[i] = entry.region();
            areas[i] = entry.area();
        }

        table = new Table(starts, ends, regions, areas);
        loadedAtEpochMs = System.currentTimeMillis();
        skippedLines = skipped;

        if (entries.isEmpty()) {
            log.warn("地域前缀表为空，就近调度将退化为全局加权轮询: location={}", location);
        } else {
            log.info("地域前缀表载入完成: location={}, entries={}, skipped={}", location, entries.size(), skipped);
        }
        return true;
    }

    @Override
    public GeoLocation lookup(String ipAddress) {
        long value = IpAddresses.parseIpv4(ipAddress);
        if (value == IpAddresses.INVALID) {
            return null;
        }
        // 内网 / 回环 / 保留地址没有地域语义，必须返回 null 而不是猜一个地域
        if (IpAddresses.isPrivateOrSpecial(value)) {
            return null;
        }

        Table current = this.table;
        long[] starts = current.starts();
        if (starts.length == 0) {
            return null;
        }

        // 找到第一个「起始地址 > 目标地址」的位置，其前一个即候选区间
        int index = upperBoundFirstGreater(starts, value) - 1;
        if (index >= 0 && value <= current.ends()[index]) {
            return new GeoLocation(current.regions()[index], current.areas()[index], MODE);
        }
        return null;
    }

    @Override
    public String mode() {
        return MODE;
    }

    @Override
    public boolean reload() {
        return load();
    }

    @Override
    public int entryCount() {
        return table.size();
    }

    /** 最近一次载入完成的时间戳（毫秒）。 */
    public long loadedAtEpochMs() {
        return loadedAtEpochMs;
    }

    /** 最近一次载入中解析失败的行数。 */
    public int skippedLines() {
        return skippedLines;
    }

    /** 数据源位置（配置值原样）。 */
    public String location() {
        return location;
    }

    // ------------------------------------------------------------------
    // 解析
    // ------------------------------------------------------------------

    /**
     * 解析一行 CSV。
     *
     * @return 解析成功返回条目；空行 / 注释 / 格式非法返回 {@code null}
     */
    private Entry parseLine(String rawLine) {
        String line = stripComment(rawLine);
        if (line == null) {
            return null;
        }
        String[] parts = line.split(",");
        if (parts.length < 2) {
            return null;
        }

        long start;
        long end;
        String region;
        String area;
        String first = parts[0].trim();

        if (first.indexOf('/') >= 0) {
            // CIDR 形式：网段,region[,area]
            long[] range = cidrToRange(first);
            if (range == null) {
                return null;
            }
            start = range[0];
            end = range[1];
            region = parts[1].trim();
            area = parts.length > 2 ? parts[2].trim() : null;
        } else {
            // 区间形式：起始IP,结束IP,region[,area]
            if (parts.length < 3) {
                return null;
            }
            start = IpAddresses.parseIpv4(first);
            end = IpAddresses.parseIpv4(parts[1].trim());
            region = parts[2].trim();
            area = parts.length > 3 ? parts[3].trim() : null;
        }

        if (start == IpAddresses.INVALID || end == IpAddresses.INVALID || start > end) {
            return null;
        }
        String normalizedRegion = RegionMapping.normalize(region);
        if (normalizedRegion == null || RegionMapping.isDefault(normalizedRegion)) {
            return null;
        }
        String normalizedArea = RegionMapping.normalize(area);
        if (normalizedArea == null) {
            // area 可省略，按地域自动推导
            normalizedArea = RegionMapping.areaOf(normalizedRegion);
        }
        return new Entry(start, end, normalizedRegion, normalizedArea);
    }

    /** 去掉 {@code #} 之后的内容并 trim；结果为空返回 {@code null}。 */
    private static String stripComment(String line) {
        int hash = line.indexOf('#');
        String value = (hash >= 0 ? line.substring(0, hash) : line).trim();
        return value.isEmpty() ? null : value;
    }

    private static boolean isBlankOrComment(String line) {
        return stripComment(line) == null;
    }

    /**
     * CIDR 转 (起始地址, 结束地址)。
     *
     * @return 长度 2 的数组；格式非法返回 {@code null}
     */
    static long[] cidrToRange(String cidr) {
        int slash = cidr.indexOf('/');
        if (slash <= 0) {
            return null;
        }
        long base = IpAddresses.parseIpv4(cidr.substring(0, slash));
        if (base == IpAddresses.INVALID) {
            return null;
        }
        int bits;
        try {
            bits = Integer.parseInt(cidr.substring(slash + 1).trim());
        } catch (NumberFormatException e) {
            return null;
        }
        if (bits < 0 || bits > 32) {
            return null;
        }
        long mask = bits == 0 ? 0L : (0xFFFFFFFFL << (32 - bits)) & 0xFFFFFFFFL;
        long network = base & mask;
        long broadcast = network | (~mask & 0xFFFFFFFFL);
        return new long[]{network, broadcast};
    }

    /**
     * 二分求「第一个大于 value 的下标」。
     */
    private static int upperBoundFirstGreater(long[] sorted, long value) {
        int low = 0;
        int high = sorted.length;
        while (low < high) {
            int mid = (low + high) >>> 1;
            if (sorted[mid] <= value) {
                low = mid + 1;
            } else {
                high = mid;
            }
        }
        return low;
    }

    private InputStream openStream() throws IOException {
        if (location == null || location.isBlank()) {
            return null;
        }
        if (location.startsWith("classpath:")) {
            ClassPathResource resource = new ClassPathResource(location.substring("classpath:".length()));
            return resource.exists() ? resource.getInputStream() : null;
        }
        Path path = Paths.get(location);
        return Files.isReadable(path) ? Files.newInputStream(path) : null;
    }

    /** 单条区间。 */
    private record Entry(long start, long end, String region, String area) {
    }

    /** 不可变前缀表。整体替换，因此读路径无需加锁。 */
    private record Table(long[] starts, long[] ends, String[] regions, String[] areas) {

        static final Table EMPTY = new Table(new long[0], new long[0], new String[0], new String[0]);

        int size() {
            return starts.length;
        }

        @Override
        public String toString() {
            return "Table[size=" + size() + "]";
        }

        @Override
        public boolean equals(Object other) {
            return other instanceof Table t && Arrays.equals(starts, t.starts) && Arrays.equals(ends, t.ends);
        }

        @Override
        public int hashCode() {
            return Arrays.hashCode(starts) * 31 + Arrays.hashCode(ends);
        }
    }
}

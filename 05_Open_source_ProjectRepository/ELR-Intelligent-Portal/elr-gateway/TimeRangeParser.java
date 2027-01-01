
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class TimeRangeParser {

    private static final String LOG_PATTERN = "log set record <csp> - (\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}) - (\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}) files";

    public static void main(String[] args) {
        String logCommand = "log set record <csp> - 2026-04-20 00:00 - 2026-04-20 23:59 files";
        
        try {
            TimeRange range = parseTimeRange(logCommand);
            if (range != null) {
                System.out.println("解析成功:");
                System.out.println("开始时间: " + range.getStartTime());
                System.out.println("结束时间: " + range.getEndTime());
            } else {
                System.out.println("解析失败: 格式不匹配");
            }
        } catch (Exception e) {
            System.err.println("发生错误: " + e.getMessage());
        }
    }

    /**
     * 解析日志命令中的时间范围
     * @param command 日志命令字符串
     * @return TimeRange对象，包含开始和结束时间，如果解析失败返回null
     */
    public static TimeRange parseTimeRange(String command) {
        if (command == null || command.isEmpty()) {
            return null;
        }

        Pattern pattern = Pattern.compile(LOG_PATTERN);
        Matcher matcher = pattern.matcher(command);

        if (matcher.find()) {
            String startTimeStr = matcher.group(1);
            String endTimeStr = matcher.group(2);

            DateTimeFormatter formatter = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm");
            
            LocalDateTime startTime = LocalDateTime.parse(startTimeStr, formatter);
            LocalDateTime endTime = LocalDateTime.parse(endTimeStr, formatter);

            return new TimeRange(startTime, endTime);
        }
        
        return null;
    }

    /**
     * 内部类，用于封装时间范围
     */
    public static class TimeRange {
        private final LocalDateTime startTime;
        private final LocalDateTime endTime;

        public TimeRange(LocalDateTime startTime, LocalDateTime endTime) {
            this.startTime = startTime;
            this.endTime = endTime;
        }

        public LocalDateTime getStartTime() {
            return startTime;
        }

        public LocalDateTime getEndTime() {
            return endTime;
        }

        @Override
        public String toString() {
            return "TimeRange{" +
                    "startTime=" + startTime +
                    ", endTime=" + endTime +
                    '}';
        }
    }
}

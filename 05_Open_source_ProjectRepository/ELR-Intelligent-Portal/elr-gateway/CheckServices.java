import java.sql.*;

public class CheckServices {
    public static void main(String[] args) {
        try {
            // 加载 SQLite 驱动
            Class.forName("org.sqlite.JDBC");

            // 数据库文件路径
            String dbPath = "data/elr-gateway_db.odb";

            // 连接数据库
            Connection connection = DriverManager.getConnection("jdbc:sqlite:" + dbPath);
            System.out.println("数据库连接成功 jdbc:sqlite:" + dbPath);

            // 查询微服务表
            String sql = "SELECT * FROM gateway_services";
            Statement statement = connection.createStatement();
            ResultSet resultSet = statement.executeQuery(sql);

            System.out.println("\n微服务列表");
            System.out.println("-------------------------------------------");
            System.out.println("ID | Service ID | Service Name | Status");
            System.out.println("-------------------------------------------");

            boolean hasServices = false;
            while (resultSet.next()) {
                hasServices = true;
                int id = resultSet.getInt("id");
                String serviceId = resultSet.getString("service_id");
                String serviceName = resultSet.getString("service_name");
                int status = resultSet.getInt("status");

                System.out.printf("%d | %s | %s | %s\n",
                    id, serviceId, serviceName, status == 1 ? "活跃" : "禁用");
            }

            if (!hasServices) {
                System.out.println("没有注册的微服务");
            }

            // 关闭资源
            resultSet.close();
            statement.close();
            connection.close();

        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}

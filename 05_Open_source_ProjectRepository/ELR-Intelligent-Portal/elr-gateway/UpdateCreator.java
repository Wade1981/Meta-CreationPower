import java.sql.*;

public class UpdateCreator {
    public static void main(String[] args) {
        String dbPath = "data/elr-gateway_db.odb";
        String url = "jdbc:sqlite:" + dbPath;

        try (Connection conn = DriverManager.getConnection(url)) {
            if (conn != null) {
                Statement stmt = conn.createStatement();

                // Add creator column if not exists
                try {
                    stmt.execute("ALTER TABLE gateway_admin ADD COLUMN creator TEXT");
                    System.out.println("Column 'creator' added successfully");
                } catch (SQLException e) {
                    if (e.getMessage().contains("duplicate column name")) {
                        System.out.println("Column 'creator' already exists");
                    } else {
                        throw e;
                    }
                }

                // Update creator for admin (created by system or itself as the first admin)
                stmt.execute("UPDATE gateway_admin SET creator = 'system' WHERE username = 'admin' AND creator IS NULL");
                System.out.println("Updated creator for admin");

                // Update creator for x54sir (created by admin)
                stmt.execute("UPDATE gateway_admin SET creator = 'admin' WHERE username = 'x54sir' AND creator IS NULL");
                System.out.println("Updated creator for x54sir");

                // Update creator for x54sirtest and x54sirtest12 (created by x54sir)
                stmt.execute("UPDATE gateway_admin SET creator = 'x54sir' WHERE username IN ('x54sirtest', 'x54sirtest12') AND creator IS NULL");
                System.out.println("Updated creator for x54sirtest and x54sirtest12");

                // Verify the updates
                ResultSet rs = stmt.executeQuery("SELECT username, role, creator FROM gateway_admin");
                System.out.println("\nCurrent admin data:");
                while (rs.next()) {
                    System.out.println("  username=" + rs.getString("username") +
                                     ", role=" + rs.getString("role") +
                                     ", creator=" + rs.getString("creator"));
                }

                stmt.close();
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}
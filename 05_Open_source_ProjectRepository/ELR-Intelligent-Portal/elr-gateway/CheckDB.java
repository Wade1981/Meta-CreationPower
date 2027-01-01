import java.sql.*;
import java.util.*;

public class CheckDB {
    public static void main(String[] args) {
        try {
            // Load SQLite JDBC driver
            Class.forName("org.sqlite.JDBC");
            System.out.println("SQLite JDBC driver loaded");
        } catch (ClassNotFoundException e) {
            System.err.println("SQLite JDBC driver not found");
            return;
        }

        String dbPath = "data/elr-gateway_db.odb";
        String url = "jdbc:sqlite:" + dbPath;

        try (Connection conn = DriverManager.getConnection(url)) {
            System.out.println("Connected to database: " + dbPath);
            System.out.println();

            Statement stmt = conn.createStatement();

            // Check table structure
            System.out.println("gateway_admin table structure:");
            ResultSet rs = stmt.executeQuery("PRAGMA table_info(gateway_admin)");
            List<String> columns = new ArrayList<>();
            while (rs.next()) {
                String colName = rs.getString("name");
                String colType = rs.getString("type");
                columns.add(colName);
                System.out.println("  " + colName + " (" + colType + ")");
            }
            rs.close();
            System.out.println();

            if (columns.contains("creator")) {
                System.out.println("Column 'creator' EXISTS");
            } else {
                System.out.println("Column 'creator' DOES NOT EXIST");
            }
            System.out.println();

            // Query all admins
            System.out.println("Admin accounts:");
            rs = stmt.executeQuery("SELECT id, username, role, creator FROM gateway_admin");
            while (rs.next()) {
                int id = rs.getInt("id");
                String username = rs.getString("username");
                String role = rs.getString("role");
                String creator = rs.getString("creator");
                System.out.println("  ID: " + id + ", Username: " + username + ", Role: " + role + ", Creator: " + creator);
            }
            rs.close();

            stmt.close();

        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}
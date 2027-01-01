package com.elr.gateway;

import java.sql.*;
import org.sqlite.JDBC;

public class UpdateCreator {
    public static void main(String[] args) {
        try {
            Class.forName("org.sqlite.JDBC");
        } catch (ClassNotFoundException e) {
            System.err.println("SQLite JDBC driver not found");
            e.printStackTrace();
            return;
        }

        String dbPath = "data/elr-gateway_db.odb";
        String url = "jdbc:sqlite:" + dbPath;

        try (Connection conn = DriverManager.getConnection(url)) {
            System.out.println("Connected to database");

            Statement stmt = conn.createStatement();

            // Check if creator column exists
            ResultSet rs = stmt.executeQuery("PRAGMA table_info(gateway_admin)");
            boolean creatorExists = false;
            while (rs.next()) {
                String colName = rs.getString("name");
                if ("creator".equals(colName)) {
                    creatorExists = true;
                    break;
                }
            }
            rs.close();

            if (!creatorExists) {
                // Add creator column
                stmt.execute("ALTER TABLE gateway_admin ADD COLUMN creator TEXT");
                System.out.println("Column 'creator' added");
            }

            // Update admin's creator to "system"
            int updated = stmt.executeUpdate("UPDATE gateway_admin SET creator = 'system' WHERE username = 'admin'");
            System.out.println("Updated admin creator: " + updated + " rows");

            // Update x54sir's creator to "admin"
            updated = stmt.executeUpdate("UPDATE gateway_admin SET creator = 'admin' WHERE username = 'x54sir'");
            System.out.println("Updated x54sir creator: " + updated + " rows");

            // Update x54sirtest's creator to "x54sir"
            updated = stmt.executeUpdate("UPDATE gateway_admin SET creator = 'x54sir' WHERE username = 'x54sirtest'");
            System.out.println("Updated x54sirtest creator: " + updated + " rows");

            // Update x54sirtest12's creator to "x54sir"
            updated = stmt.executeUpdate("UPDATE gateway_admin SET creator = 'x54sir' WHERE username = 'x54sirtest12'");
            System.out.println("Updated x54sirtest12 creator: " + updated + " rows");

            // Verify
            System.out.println("\nCurrent admin data:");
            rs = stmt.executeQuery("SELECT id, username, role, creator FROM gateway_admin");
            while (rs.next()) {
                System.out.println("  ID: " + rs.getInt("id") +
                                 ", Username: " + rs.getString("username") +
                                 ", Role: " + rs.getString("role") +
                                 ", Creator: " + rs.getString("creator"));
            }
            rs.close();

            stmt.close();
            System.out.println("\nDone!");

        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}
package com.elr.gateway.persistence.dialect;

import java.util.StringJoiner;

/**
 * SQLite 方言。
 *
 * <p>与历史版本产出的表结构保持完全一致，保证升级后已有 {@code data/elr-gateway_db.odb}
 * 可被无缝继续使用。</p>
 */
public class SqliteDialect implements SqlDialect {

    @Override
    public String name() {
        return "sqlite";
    }

    @Override
    public String autoIncrementPk() {
        return "INTEGER PRIMARY KEY AUTOINCREMENT";
    }

    @Override
    public String insertIgnore(String table, String[] columns, String[][] rows) {
        StringBuilder sb = new StringBuilder("INSERT OR IGNORE INTO ")
                .append(table)
                .append(" (")
                .append(String.join(", ", columns))
                .append(") VALUES ");

        StringJoiner rowJoiner = new StringJoiner(", ");
        for (String[] row : rows) {
            rowJoiner.add("(" + String.join(", ", row) + ")");
        }
        return sb.append(rowJoiner).toString();
    }

    @Override
    public boolean supportsUpdateTimeTrigger() {
        return false;
    }

    @Override
    public String tableExistsSql(String table) {
        return "SELECT name AS c FROM sqlite_master WHERE type='table' AND name='" + table + "'";
    }
}

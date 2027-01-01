package com.elr.gateway.persistence.spi;

import java.sql.Connection;
import java.sql.SQLException;

/**
 * 连接提供者：屏蔽「SQLite 共享单连接」与「PostgreSQL 连接池」的差异。
 *
 * <p>调用方只关心「拿到一个可用连接」和「写操作是否需要串行化」，不关心底层形态。</p>
 */
public interface ConnectionProvider extends AutoCloseable {

    /**
     * 取得连接。
     *
     * <p><b>语义差异需注意</b>：</p>
     * <ul>
     *   <li>SQLite —— 返回同一个长生命周期共享连接，调用方<b>不应</b>关闭它。</li>
     *   <li>PostgreSQL —— 从池中借出，调用方<b>应当</b>关闭以归还连接。</li>
     * </ul>
     *
     * <p>因此需要跨后端通用的取连接方式请使用
     * {@link com.elr.gateway.persistence.DatabaseManager} 提供的门面方法，
     * 它们会自行处理归还逻辑。</p>
     */
    Connection getConnection() throws SQLException;

    /**
     * 是否返回同一份共享长连接。
     *
     * <p>返回 {@code true} 时，调用方<b>绝不能</b>关闭连接——那会把全局连接关掉；
     * 返回 {@code false} 时，调用方<b>必须</b>关闭连接以归还连接池。</p>
     */
    boolean sharesSingleConnection();

    /**
     * 写操作串行化闸门。SQLite 返回独占闸门，PostgreSQL 返回空闸门。
     */
    WriteGate writeGate();

    /**
     * 连接是否健康。供健康检查复用。
     */
    boolean isHealthy();

    /**
     * 后端描述，用于启动日志与诊断，例如 {@code sqlite(path=data/elr-gateway_db.odb)}。
     */
    String describe();

    /**
     * JDBC URL，用于诊断与 CLI 展示。
     */
    String jdbcUrl();

    /**
     * 释放底层资源。
     */
    @Override
    void close();
}

//go:build windows

package elr

// windowsSandboxProvider Windows 个人设备端沙箱提供者
// 当前为进程级隔离（Windows Container → WSL → AppContainer → 基础文件系统隔离 + Job Object 降级链）
type windowsSandboxProvider struct{}

func newPlatformProvider() SandboxProvider {
	return &windowsSandboxProvider{}
}

func (p *windowsSandboxProvider) Name() string {
	return "windows"
}

func (p *windowsSandboxProvider) Capabilities() Capabilities {
	return Capabilities{
		Platform:          "windows",
		IsolationLevel:    IsolationLevelL2,
		MaxIsolationLevel: IsolationLevelL2,
		KVM:               false,
		Reflink:           false,
		EBPF:              false,
		Snapshot:          true,
		EgressPolicy:      true,
		// 凭证注入代理由 P2a 本地回环代理实现（明文仅存宿主环境变量）
		CredentialInjection: true,
		// 快照为目录级降级实现（partial）：只有 fs-only，full 显式报错
		SnapshotModes: []string{string(SnapshotModeFSOnly)},
		Notes: []string{
			"当前为进程级隔离（Job Object + AppContainer 降级链），非硬件隔离",
			"无 KVM 等价物：硬件级隔离(L4)不可用，仅算力中心 Linux 节点可提供",
			"出网门控已接入：每容器独立沙箱二进制 + Windows 防火墙按路径封堵非回环出网，真实放行由本地代理按白名单裁决（需管理员权限）",
			"快照已接入（partial）：目录级全量复制实现 fs-only 派生；无 CoW 与进程状态捕获，full 模式显式报错（VSS 为后续升级项）",
			"reflink 未接入：NTFS 不支持 CoW 快照，ReFS 支持但当前未探测",
		},
	}
}

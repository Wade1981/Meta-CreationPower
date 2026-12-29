//go:build darwin

package elr

import (
	"os"
	"syscall"
)

// darwinSandboxProvider macOS 个人设备端沙箱提供者
// 规划使用 seatbelt（sandbox-exec）+ spctl 实现 L2 进程级隔离
type darwinSandboxProvider struct{}

func newPlatformProvider() SandboxProvider {
	return &darwinSandboxProvider{}
}

func (p *darwinSandboxProvider) Name() string {
	return "darwin"
}

func (p *darwinSandboxProvider) Capabilities() Capabilities {
	seatbelt := fileExists("/usr/bin/sandbox-exec")
	apfs := detectAPFS()

	notes := []string{
		"当前隔离实现尚未接入（SimplePlatform），L2 seatbelt 隔离为规划目标",
		"无 KVM/eBPF 等价物：硬件级隔离(L4)与 eBPF 出网门控不可用",
	}
	if seatbelt {
		notes = append(notes, "检测到 sandbox-exec：可实现 seatbelt 进程级隔离(L2)")
	} else {
		notes = append(notes, "未检测到 sandbox-exec：seatbelt 隔离不可用")
	}
	if apfs {
		notes = append(notes, "数据目录位于 APFS：快照已接入（clonefile），支持 full/fs-only；full 仅覆盖文件系统与容器配置，进程状态未捕获")
	} else {
		notes = append(notes, "数据目录非 APFS：clonefile 不可用，快照创建将直接报错（不做全量复制降级）")
	}

	var snapshotModes []string
	if apfs {
		snapshotModes = []string{string(SnapshotModeFull), string(SnapshotModeFSOnly)}
	}

	return Capabilities{
		Platform:            "darwin",
		IsolationLevel:      IsolationLevelL1,
		MaxIsolationLevel:   IsolationLevelL2,
		KVM:                 false,
		Reflink:             apfs,
		EBPF:                false,
		Snapshot:            apfs,
		EgressPolicy:        false,
		CredentialInjection: false,
		SnapshotModes:       snapshotModes,
		Notes:               notes,
	}
}

func fileExists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

// detectAPFS 探测数据目录所在文件系统是否为 APFS
func detectAPFS() bool {
	path := "./data"
	if !fileExists(path) {
		path = "."
	}
	var st syscall.Statfs_t
	if err := syscall.Statfs(path, &st); err != nil {
		return false
	}
	return fstypeName(st.Fstypename[:]) == "apfs"
}

func fstypeName(b []int8) string {
	out := make([]byte, 0, len(b))
	for _, c := range b {
		if c == 0 {
			break
		}
		out = append(out, byte(c))
	}
	return string(out)
}

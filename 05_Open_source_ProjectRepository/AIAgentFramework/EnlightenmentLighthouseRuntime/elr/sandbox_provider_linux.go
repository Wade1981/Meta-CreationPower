//go:build linux

package elr

import (
	"os"
	"strconv"
	"strings"
	"syscall"
)

// Linux 文件系统 magic（用于 reflink/CoW 能力探测）
const (
	xfsSuperMagic   = 0x58465342
	btrfsSuperMagic = 0x9123683E
)

// linuxSandboxProvider Linux 沙箱提供者
// 个人设备端目标为 L3（user namespace + cgroup）；算力中心节点具备 KVM 时可达 L4
type linuxSandboxProvider struct{}

func newPlatformProvider() SandboxProvider {
	return &linuxSandboxProvider{}
}

func (p *linuxSandboxProvider) Name() string {
	return "linux"
}

func (p *linuxSandboxProvider) Capabilities() Capabilities {
	kvm := fileExists("/dev/kvm")
	kernelOK := kernelAtLeast(5, 10)
	ebpf := fileExists("/sys/fs/bpf") && kernelOK
	reflink := detectReflink()

	maxLevel := IsolationLevelL3
	notes := []string{
		"当前隔离实现尚未接入（SimplePlatform），L3 命名空间隔离为规划目标",
	}
	if kvm {
		maxLevel = IsolationLevelL4
		notes = append(notes, "检测到 /dev/kvm：可作为算力中心节点提供硬件级隔离(L4 MicroVM)")
	} else {
		notes = append(notes, "未检测到 /dev/kvm：硬件级隔离(L4)不可用，仅能提供命名空间级隔离(L3)")
	}
	if !reflink {
		notes = append(notes, "数据目录所在文件系统非 XFS/btrfs：CoW 快照不可用，快照创建将直接报错（不做全量复制降级）")
	} else {
		notes = append(notes, "快照已接入：reflink(FICLONE) 实现 full/fs-only；full 仅覆盖文件系统与容器配置，进程/内存状态待 L3 后端接入")
	}
	if !kernelOK {
		notes = append(notes, "内核版本低于 5.10：eBPF 出网门控不可用")
	} else if !fileExists("/sys/fs/bpf") {
		notes = append(notes, "/sys/fs/bpf 未挂载：eBPF 出网门控不可用")
	}
	notes = append(notes, "出网门控能力尚未接入（P2）")

	var snapshotModes []string
	if reflink {
		snapshotModes = []string{string(SnapshotModeFull), string(SnapshotModeFSOnly)}
	}

	return Capabilities{
		Platform:            "linux",
		IsolationLevel:      IsolationLevelL1,
		MaxIsolationLevel:   maxLevel,
		KVM:                 kvm,
		Reflink:             reflink,
		EBPF:                ebpf,
		Snapshot:            reflink,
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

// kernelAtLeast 检测内核版本是否达到 major.minor
func kernelAtLeast(major, minor int) bool {
	data, err := os.ReadFile("/proc/sys/kernel/osrelease")
	if err != nil {
		return false
	}
	parts := strings.Split(strings.TrimSpace(string(data)), ".")
	if len(parts) < 2 {
		return false
	}
	maj, err1 := strconv.Atoi(parts[0])
	minStr := parts[1]
	// 去掉可能的非数字后缀
	for i, r := range minStr {
		if r < '0' || r > '9' {
			minStr = minStr[:i]
			break
		}
	}
	min, err2 := strconv.Atoi(minStr)
	if err1 != nil || err2 != nil {
		return false
	}
	if maj != major {
		return maj > major
	}
	return min >= minor
}

// detectReflink 探测数据目录所在文件系统是否支持 CoW（XFS/btrfs）
func detectReflink() bool {
	path := "./data"
	if !fileExists(path) {
		path = "."
	}
	var st syscall.Statfs_t
	if err := syscall.Statfs(path, &st); err != nil {
		return false
	}
	switch uint64(st.Type) {
	case xfsSuperMagic, btrfsSuperMagic:
		return true
	default:
		return false
	}
}

//go:build windows

package egress

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

type recordedCommand struct {
	name string
	args []string
}

type fakeRunner struct {
	commands []recordedCommand
	failOn   string
}

func (f *fakeRunner) Run(name string, args ...string) ([]byte, error) {
	f.commands = append(f.commands, recordedCommand{name: name, args: append([]string(nil), args...)})
	joined := strings.Join(args, " ")
	if f.failOn != "" && strings.Contains(joined, f.failOn) {
		return []byte("failed"), os.ErrInvalid
	}
	if strings.Contains(joined, "show allprofiles state") {
		return []byte("Domain Profile Settings:\nState ON\nPrivate Profile Settings:\nState ON\nPublic Profile Settings:\nState ON\n"), nil
	}
	if strings.Contains(joined, "show") {
		for _, arg := range args {
			if strings.HasPrefix(arg, "name=") {
				return []byte("Rule Name: " + strings.TrimPrefix(arg, "name=")), nil
			}
		}
	}
	return []byte("Ok."), nil
}

func TestWindowsProviderAddsScopedRules(t *testing.T) {
	workDir := t.TempDir()
	exe := filepath.Join(workDir, "elr-sandbox.exe")
	if err := os.WriteFile(exe, []byte("stub"), 0o755); err != nil {
		t.Fatalf("write exe stub: %v", err)
	}
	runner := &fakeRunner{}
	provider := &windowsProvider{runner: runner}

	policy := Policy{DefaultDeny: true, DNSDeny: true, Version: "cac-1"}
	if err := provider.Apply("elr-1", Target{Executable: exe}, policy); err != nil {
		t.Fatalf("apply: %v", err)
	}

	var added []string
	for _, command := range runner.commands {
		if len(command.args) > 2 && command.args[2] == "add" {
			added = append(added, strings.Join(command.args, " "))
		}
	}
	if len(added) != 4 {
		t.Fatalf("expected 4 firewall rules, got %d: %v", len(added), added)
	}
	joined := strings.Join(added, "\n")
	for _, want := range []string{"ELR-CAC-elr-1-V4", "ELR-CAC-elr-1-V6", "ELR-CAC-elr-1-DNS-UDP", "ELR-CAC-elr-1-DNS-TCP", "program=" + resolveProgramPath(exe), "action=block", "dir=out"} {
		if !strings.Contains(joined, want) {
			t.Errorf("rules missing %q:\n%s", want, joined)
		}
	}
	if !strings.Contains(joined, "remoteip=0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255") {
		t.Errorf("IPv4 rule must exclude loopback:\n%s", joined)
	}
}

func TestWindowsProviderOmitsDNSRulesWhenAllowed(t *testing.T) {
	workDir := t.TempDir()
	exe := filepath.Join(workDir, "elr-sandbox.exe")
	if err := os.WriteFile(exe, []byte("stub"), 0o755); err != nil {
		t.Fatalf("write exe stub: %v", err)
	}
	runner := &fakeRunner{}
	provider := &windowsProvider{runner: runner}

	if err := provider.Apply("elr-2", Target{Executable: exe}, Policy{Allowlist: []string{"ok.example"}}); err != nil {
		t.Fatalf("apply: %v", err)
	}
	for _, command := range runner.commands {
		if strings.Contains(strings.Join(command.args, " "), "remoteport=53") {
			t.Fatalf("DNS rule must be absent when DNSDeny=false: %v", command.args)
		}
	}
}

func TestWindowsProviderFailsWhenRuleNotApplied(t *testing.T) {
	workDir := t.TempDir()
	exe := filepath.Join(workDir, "elr-sandbox.exe")
	if err := os.WriteFile(exe, []byte("stub"), 0o755); err != nil {
		t.Fatalf("write exe stub: %v", err)
	}
	runner := &fakeRunner{failOn: "add"}
	provider := NewOSProvider(runner)

	if err := provider.Apply("elr-3", Target{Executable: exe}, DenyAll("cac-1")); err == nil {
		t.Fatal("expected error when firewall add fails")
	}
}

func TestDecodeConsoleOutput(t *testing.T) {
	utf16 := []byte{'S', 0, 't', 0, 'a', 0, 't', 0, 'e', 0, ' ', 0, 'O', 0, 'N', 0}
	if got := decodeConsoleOutput(utf16); got != "State ON" {
		t.Fatalf("utf16 decode = %q", got)
	}
	if got := decodeConsoleOutput([]byte("State ON")); got != "State ON" {
		t.Fatalf("ascii decode = %q", got)
	}
}

func TestFirewallStateRequiresAllProfilesOn(t *testing.T) {
	provider := &windowsProvider{runner: &stateRunner{output: "Domain Profile Settings:\r\nState ON\r\nPrivate Profile Settings:\r\nState OFF\r\n"}}
	if err := provider.ensureFirewallEnabled(); err == nil {
		t.Fatal("expected error when any profile is OFF")
	}
	provider = &windowsProvider{runner: &stateRunner{output: "State ON\nState ON\nState ON\n"}}
	if err := provider.ensureFirewallEnabled(); err != nil {
		t.Fatalf("all ON should pass: %v", err)
	}
}

type stateRunner struct {
	output string
}

func (s *stateRunner) Run(string, ...string) ([]byte, error) { return []byte(s.output), nil }

func TestLocalRulesEffectiveRejectsGpoStoreOnly(t *testing.T) {
	provider := &windowsProvider{runner: &stateRunner{output: "LocalFirewallRules  N/A (GPO-store only)\n"}}
	if err := provider.ensureLocalRulesEffective(); err == nil {
		t.Fatal("expected error for GPO-store only firewall")
	}
	provider = &windowsProvider{runner: &stateRunner{output: "LocalFirewallRules  Yes\n"}}
	if err := provider.ensureLocalRulesEffective(); err != nil {
		t.Fatalf("normal policy store should pass: %v", err)
	}
}

func TestWindowsProviderRejectsMissingExecutable(t *testing.T) {
	provider := NewOSProvider(&fakeRunner{})
	if err := provider.Apply("elr-4", Target{Executable: filepath.Join(t.TempDir(), "missing.exe")}, DenyAll("cac-1")); err == nil {
		t.Fatal("expected error for missing sandbox executable")
	}
}

package egress

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

type fakeProvider struct {
	name      string
	applied   []Policy
	removed   int
	applyErr  error
	removeErr error
}

func (f *fakeProvider) Name() string { return f.name }

func (f *fakeProvider) Apply(_ string, _ Target, policy Policy) error {
	f.applied = append(f.applied, policy)
	return f.applyErr
}

func (f *fakeProvider) Remove(_ string) error {
	f.removed++
	return f.removeErr
}

func newTestManager(t *testing.T, provider OSProvider, workDir string) *Manager {
	t.Helper()
	resolve := func(containerID string) (Target, error) {
		return Target{ContainerID: containerID, WorkDir: workDir, Executable: filepath.Join(workDir, "elr-sandbox.exe")}, nil
	}
	return NewManager(provider, resolve, nil)
}

func TestManagerApplyWritesEndpointAndPolicy(t *testing.T) {
	workDir := t.TempDir()
	provider := &fakeProvider{name: "fake"}
	manager := newTestManager(t, provider, workDir)

	policy := Policy{DefaultDeny: true, Allowlist: []string{"ok.example"}, Version: "cac-3"}
	addr, err := manager.Apply(context.Background(), "c1", policy)
	if err != nil {
		t.Fatalf("apply: %v", err)
	}
	if addr == "" || provider.applied[0].Version != "cac-3" {
		t.Fatalf("apply result addr=%q applied=%+v", addr, provider.applied)
	}
	endpoint, err := ReadEndpoint(workDir)
	if err != nil {
		t.Fatalf("read endpoint: %v", err)
	}
	if endpoint.Proxy != addr || endpoint.Version != "cac-3" {
		t.Fatalf("endpoint = %+v", endpoint)
	}
	if current, ok := manager.ApplyPolicy("c1"); !ok || !current.DefaultDeny {
		t.Fatalf("proxy policy = %+v", current)
	}

	if err = manager.Remove(context.Background(), "c1"); err != nil {
		t.Fatalf("remove: %v", err)
	}
	if provider.removed != 1 || manager.ProxyAddress("c1") != "" {
		t.Fatalf("remove did not clean up: removed=%d addr=%q", provider.removed, manager.ProxyAddress("c1"))
	}
	if _, err = os.Stat(filepath.Join(workDir, endpointFileName)); !os.IsNotExist(err) {
		t.Fatalf("endpoint file should be removed, stat err = %v", err)
	}
}

func TestManagerApplyFailureRollsBackProxy(t *testing.T) {
	workDir := t.TempDir()
	provider := &fakeProvider{name: "fake", applyErr: errors.New("firewall denied")}
	manager := newTestManager(t, provider, workDir)

	if _, err := manager.Apply(context.Background(), "c1", DenyAll("cac-1")); !errors.Is(err, ErrOSEnforcement) {
		t.Fatalf("first apply error = %v, want ErrOSEnforcement", err)
	}
	if manager.ProxyAddress("c1") != "" {
		t.Fatal("failed first apply must not leave proxy running")
	}

	provider.applyErr = nil
	if _, err := manager.Apply(context.Background(), "c1", Policy{Allowlist: []string{"ok.example"}, Version: "cac-2"}); err != nil {
		t.Fatalf("second apply: %v", err)
	}

	provider.applyErr = errors.New("firewall denied")
	if _, err := manager.Apply(context.Background(), "c1", DenyAll("cac-3")); !errors.Is(err, ErrOSEnforcement) {
		t.Fatalf("third apply error = %v, want ErrOSEnforcement", err)
	}
	current, ok := manager.ApplyPolicy("c1")
	if !ok || current.Version != "cac-2" || current.DefaultDeny {
		t.Fatalf("proxy policy not rolled back: %+v", current)
	}
}

func TestManagerWithoutProviderFailsClosed(t *testing.T) {
	manager := NewManager(nil, func(string) (Target, error) { return Target{}, nil }, nil)
	if _, err := manager.Apply(context.Background(), "c1", DenyAll("cac-1")); !errors.Is(err, ErrOSEnforcement) {
		t.Fatalf("error = %v, want ErrOSEnforcement", err)
	}
}

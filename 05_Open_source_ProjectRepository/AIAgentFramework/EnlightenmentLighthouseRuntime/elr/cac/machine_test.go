package cac

import (
	"context"
	"errors"
	"fmt"
	"reflect"
	"testing"
)

type fakeApplier struct {
	policies []EgressPolicy
	err      error
}

func (f *fakeApplier) ApplyPolicy(_ context.Context, policy EgressPolicy) error {
	f.policies = append(f.policies, policy.Clone())
	return f.err
}

type fakeStore struct {
	snapshots []Snapshot
	err       error
}

func (f *fakeStore) Save(_ context.Context, snapshot Snapshot) error {
	f.snapshots = append(f.snapshots, snapshot.Clone())
	return f.err
}

type fakeAudit struct {
	events []AuditEvent
	err    error
}

func (f *fakeAudit) AppendAudit(_ context.Context, event AuditEvent) error {
	f.events = append(f.events, event)
	return f.err
}

func TestSevenTransitions(t *testing.T) {
	applier := &fakeApplier{}
	store := &fakeStore{}
	audit := &fakeAudit{}
	machine := NewMachine("container-1", InitialSnapshot("L2"), applier, store, audit)

	tests := []struct {
		event          Event
		want           State
		allowlist      []string
		dnsDeny        bool
		managementDeny bool
	}{
		{EventIntuition, StateClosed, nil, true, false},
		{EventBeginIncubation, StateIncubating, nil, true, false},
		{EventOpen, StateOpen, []string{" verify.example ", "verify.example", "docs.example"}, false, false},
		{EventIntuition, StateClosed, nil, true, false},
		{EventBeginIncubation, StateIncubating, nil, true, false},
		{EventDomestication, StateRollingBack, nil, true, false},
		{EventRollbackComplete, StateClosed, nil, true, false},
		{EventRootLock, StateRootLock, nil, true, true},
		{EventHumanConfirm, StateClosed, nil, true, false},
	}

	for i, test := range tests {
		got, err := machine.Transition(context.Background(), test.event, TransitionOptions{Allowlist: test.allowlist})
		if err != nil {
			t.Fatalf("step %d (%s): %v", i+1, test.event, err)
		}
		if got.State != test.want {
			t.Errorf("step %d: state = %s, want %s", i+1, got.State, test.want)
		}
		if got.Revision != uint64(i+1) {
			t.Errorf("step %d: revision = %d, want %d", i+1, got.Revision, i+1)
		}
		if got.Policy.Version != fmt.Sprintf("cac-%d", i+1) {
			t.Errorf("step %d: unexpected policy version %s", i+1, got.Policy.Version)
		}
		if got.Policy.DNSDeny != test.dnsDeny || got.Policy.ManagementDeny != test.managementDeny {
			t.Errorf("step %d: unexpected policy %+v", i+1, got.Policy)
		}
		if got.IsolationLevel != "L2" || got.UpdatedAt.IsZero() {
			t.Errorf("step %d: missing isolation or timestamp: %+v", i+1, got)
		}
	}

	openPolicy := store.snapshots[2].Policy
	if !openPolicy.DefaultDeny || !reflect.DeepEqual(openPolicy.Allowlist, []string{"verify.example", "docs.example"}) {
		t.Errorf("OPEN must use a normalized allowlist with default deny: %+v", openPolicy)
	}
	if len(audit.events) != len(tests) {
		t.Fatalf("audit events = %d, want %d", len(audit.events), len(tests))
	}
	last := audit.events[len(audit.events)-1]
	if !last.Success || last.ResultState != StateClosed || last.IsolationLevel != "L2" || last.Revision != uint64(len(tests)) {
		t.Errorf("success audit missing committed state: %+v", last)
	}
}

func TestRootLockFromEveryState(t *testing.T) {
	states := []State{StateOpen, StateClosed, StateIncubating, StateRollingBack, StateRootLock}
	for _, state := range states {
		initial := InitialSnapshot("L3")
		initial.State = state
		machine := NewMachine("container-1", initial, &fakeApplier{}, &fakeStore{}, nil)
		got, err := machine.Transition(context.Background(), EventRootLock, TransitionOptions{})
		if err != nil || got.State != StateRootLock || !got.Policy.ManagementDeny {
			t.Errorf("root_lock from %s: snapshot=%+v err=%v", state, got, err)
		}
	}
}

func TestInvalidTransitionDoesNothing(t *testing.T) {
	tests := []struct {
		from  State
		event Event
	}{
		{StateOpen, EventOpen},
		{StateClosed, EventHumanConfirm},
		{StateIncubating, EventIntuition},
		{StateRootLock, EventOpen},
	}
	for _, test := range tests {
		initial := InitialSnapshot("L2")
		initial.State = test.from
		initial.Revision = 8
		applier := &fakeApplier{}
		store := &fakeStore{}
		machine := NewMachine("container-1", initial, applier, store, nil)

		got, err := machine.Transition(context.Background(), test.event, TransitionOptions{})
		if !errors.Is(err, ErrInvalidTransition) {
			t.Errorf("%s --%s: error = %v", test.from, test.event, err)
		}
		if !reflect.DeepEqual(got, initial) || !reflect.DeepEqual(machine.Snapshot(), initial) {
			t.Errorf("%s --%s: state changed: %+v", test.from, test.event, got)
		}
		if len(applier.policies) != 0 || len(store.snapshots) != 0 {
			t.Errorf("%s --%s: rejected transition reached side effects", test.from, test.event)
		}
	}
}

func TestPolicyFailureKeepsStateAndRevision(t *testing.T) {
	initial := InitialSnapshot("L2")
	initial.Revision = 4
	applier := &fakeApplier{err: errors.New("firewall unavailable")}
	store := &fakeStore{}
	audit := &fakeAudit{}
	machine := NewMachine("container-1", initial, applier, store, audit)

	got, err := machine.Transition(context.Background(), EventIntuition, TransitionOptions{})
	if !errors.Is(err, ErrPolicyApply) {
		t.Fatalf("error = %v, want ErrPolicyApply", err)
	}
	if !reflect.DeepEqual(got, initial) || !reflect.DeepEqual(machine.Snapshot(), initial) {
		t.Fatalf("policy failure changed snapshot: %+v", got)
	}
	if len(store.snapshots) != 0 {
		t.Fatal("policy failure must not persist state")
	}
	if len(audit.events) != 1 || audit.events[0].Success || audit.events[0].Revision != 4 || audit.events[0].ResultState != StateOpen {
		t.Errorf("failure audit = %+v", audit.events)
	}
}

func TestPersistenceFailureRestoresPreviousPolicy(t *testing.T) {
	initial := InitialSnapshot("L2")
	initial.Revision = 2
	applier := &fakeApplier{}
	store := &fakeStore{err: errors.New("disk full")}
	audit := &fakeAudit{}
	machine := NewMachine("container-1", initial, applier, store, audit)

	got, err := machine.Transition(context.Background(), EventIntuition, TransitionOptions{})
	if !errors.Is(err, ErrStatePersist) {
		t.Fatalf("error = %v, want ErrStatePersist", err)
	}
	if !reflect.DeepEqual(got, initial) || !reflect.DeepEqual(machine.Snapshot(), initial) {
		t.Fatalf("persistence failure changed snapshot: %+v", got)
	}
	if len(store.snapshots) != 1 || store.snapshots[0].Revision != 3 {
		t.Fatalf("persist attempts = %+v", store.snapshots)
	}
	if len(applier.policies) != 2 {
		t.Fatalf("policy calls = %d, want new policy + rollback", len(applier.policies))
	}
	if !applier.policies[0].DefaultDeny || !reflect.DeepEqual(applier.policies[1], initial.Policy) {
		t.Errorf("policy rollback = %+v", applier.policies)
	}
	if len(audit.events) != 1 || audit.events[0].Success || audit.events[0].ResultState != initial.State {
		t.Errorf("failure audit = %+v", audit.events)
	}
}

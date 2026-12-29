package egress

import (
	"reflect"
	"testing"
)

func TestMatchHost(t *testing.T) {
	tests := []struct {
		allowlist []string
		host      string
		want      bool
	}{
		{[]string{"example.com"}, "example.com", true},
		{[]string{"example.com"}, "EXAMPLE.com.", true},
		{[]string{"example.com"}, "api.example.com", false},
		{[]string{"*.example.com"}, "api.example.com", true},
		{[]string{"*.example.com"}, "example.com", false},
		{[]string{".example.com"}, "a.b.example.com", true},
		{[]string{"example.com:443"}, "example.com", true},
		{[]string{"127.0.0.1"}, "127.0.0.1:8080", true},
		{[]string{"  Example.COM  "}, "example.com", true},
		{[]string{"other.com"}, "example.com", false},
		{nil, "example.com", false},
	}
	for _, test := range tests {
		if got := MatchHost(test.allowlist, test.host); got != test.want {
			t.Errorf("MatchHost(%v, %q) = %v, want %v", test.allowlist, test.host, got, test.want)
		}
	}
}

func TestNormalizeAllowlist(t *testing.T) {
	got := NormalizeAllowlist([]string{" B.com ", "a.com", "A.com", "", "b.com"})
	want := []string{"a.com", "b.com"}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("NormalizeAllowlist = %v, want %v", got, want)
	}
}

func TestPolicyAllows(t *testing.T) {
	open := Policy{}
	if !open.Allows("anything.example") {
		t.Fatal("DefaultDeny=false must allow")
	}
	closed := DenyAll("cac-1")
	if closed.Allows("anything.example") {
		t.Fatal("deny-all must reject")
	}
	allow := Policy{DefaultDeny: true, Allowlist: []string{"ok.example"}}
	if !allow.Allows("ok.example") || allow.Allows("bad.example") {
		t.Fatal("allowlist matching failed")
	}
}

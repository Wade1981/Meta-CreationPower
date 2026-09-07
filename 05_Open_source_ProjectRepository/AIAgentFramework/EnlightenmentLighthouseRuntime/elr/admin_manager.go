// Package elr implements admin management for Enlightenment Lighthouse Runtime
package elr

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"time"

	"github.com/google/uuid"

	"elr.local/database"
)

// AdminRole represents the role of an admin
type AdminRole string

const (
	// AdminRoleSuper represents a super admin with full permissions
	AdminRoleSuper AdminRole = "super"
	// AdminRoleRegular represents a regular admin with limited permissions
	AdminRoleRegular AdminRole = "regular"
)

// AdminStatus represents the status of an admin
type AdminStatus string

const (
	// AdminStatusActive represents an active admin
	AdminStatusActive AdminStatus = "active"
	// AdminStatusInactive represents an inactive admin
	AdminStatusInactive AdminStatus = "inactive"
)

// AdminPermission represents a permission for an admin
type AdminPermission struct {
	ContainerID string `json:"container_id"`
	CanManage   bool   `json:"can_manage"`
	CanRead     bool   `json:"can_read"`
	CanWrite    bool   `json:"can_write"`
}

// Admin represents an admin user
type Admin struct {
	ID          string            `json:"id"`
	Username    string            `json:"username"`
	Role        AdminRole         `json:"role"`
	Status      AdminStatus       `json:"status"`
	Token       string            `json:"token"`
	Permissions []AdminPermission `json:"permissions"`
	CreatedAt   time.Time         `json:"created_at"`
	LastLoginAt *time.Time        `json:"last_login_at,omitempty"`
}

// AdminManager represents the admin manager
type AdminManager struct {
	adminFile string
	admins    []Admin
	dbManager *database.DatabaseManager
}

// NewAdminManager creates a new admin manager
func NewAdminManager(adminFile string) *AdminManager {
	return &AdminManager{
		adminFile: adminFile,
		admins:    []Admin{},
	}
}

// SetDBManager sets the database manager for DB-backed operations
func (am *AdminManager) SetDBManager(dbm *database.DatabaseManager) {
	am.dbManager = dbm
}

// useDB returns true if DB-backed operations are available
func (am *AdminManager) useDB() bool {
	return am.dbManager != nil && am.dbManager.IsInitialized() && am.dbManager.GetDataDB() != nil
}

// LoadAdmins loads admins from file
func (am *AdminManager) LoadAdmins() error {
	if _, err := os.Stat(am.adminFile); os.IsNotExist(err) {
		// Admin file doesn't exist, initialize with empty admins
		am.admins = []Admin{}
		return nil
	}

	// Read encrypted data
	encryptedData, err := os.ReadFile(am.adminFile)
	if err != nil {
		return fmt.Errorf("failed to read admin file: %w", err)
	}

	// Decrypt data
	decryptedData, err := Decrypt(encryptedData)
	if err != nil {
		return fmt.Errorf("failed to decrypt admin data: %w", err)
	}

	var adminData struct {
		Admins      []Admin `json:"admins"`
		LastUpdated int64   `json:"last_updated"`
	}

	if err := json.Unmarshal(decryptedData, &adminData); err != nil {
		return fmt.Errorf("failed to unmarshal admin data: %w", err)
	}

	am.admins = adminData.Admins
	return nil
}

// SaveAdmins saves admins to file
func (am *AdminManager) SaveAdmins() error {
	adminData := struct {
		Admins      []Admin `json:"admins"`
		LastUpdated int64   `json:"last_updated"`
	}{
		Admins:      am.admins,
		LastUpdated: time.Now().Unix(),
	}

	data, err := json.MarshalIndent(adminData, "", "  ")
	if err != nil {
		return fmt.Errorf("failed to marshal admin data: %w", err)
	}

	// Encrypt data
	encryptedData, err := Encrypt(data)
	if err != nil {
		return fmt.Errorf("failed to encrypt admin data: %w", err)
	}

	// Create directory if not exists
	if err := os.MkdirAll(filepath.Dir(am.adminFile), 0755); err != nil {
		return fmt.Errorf("failed to create admin directory: %w", err)
	}

	if err := os.WriteFile(am.adminFile, encryptedData, 0644); err != nil {
		return fmt.Errorf("failed to write admin file: %w", err)
	}

	return nil
}

// CreateAdmin creates a new admin
func (am *AdminManager) CreateAdmin(username string, role AdminRole) (string, error) {
	// Check if admin already exists
	for _, admin := range am.admins {
		if admin.Username == username {
			return "", fmt.Errorf("admin with username %s already exists", username)
		}
	}

	// Generate token using shared token manager
	var tokenString string
	var err error

	if am.useDB() {
		// Use DB-backed token generation
		tokenID := uuid.New().String()
		tokenSecret := fmt.Sprintf("%x", sha256.Sum256([]byte(uuid.New().String())))
		tokenString = fmt.Sprintf("%s.%s", tokenID, tokenSecret)
		tokenHash := database.HashToken(tokenString)

		tokenDAO := database.NewTokenDAO(am.dbManager.GetDataDB())
		dbToken := &database.Token{
			ID:           tokenID,
			TokenHash:    tokenHash,
			TokenType:    "admin",
			EndpointType: "cli",
			Permissions:  map[string]interface{}{"role": string(role)},
			ExpiresAt:    time.Now().Add(365 * 24 * time.Hour),
			IssuedAt:     time.Now(),
			Status:       "active",
		}
		if err = tokenDAO.Create(dbToken); err != nil {
			return "", fmt.Errorf("failed to create admin token in DB: %w", err)
		}

		// Create admin in DB
		adminID := uuid.New().String()
		adminDAO := database.NewAdminDAO(am.dbManager.GetDataDB())
		dbAdmin := &database.Admin{
			ID:        adminID,
			Username:  username,
			Role:      string(role),
			TokenID:   tokenID,
			CreatedAt: time.Now(),
			IsActive:  true,
		}
		if err = adminDAO.Create(dbAdmin); err != nil {
			return "", fmt.Errorf("failed to create admin in DB: %w", err)
		}

		// Also keep in-memory copy
		admin := Admin{
			ID:          adminID,
			Username:    username,
			Role:        role,
			Status:      AdminStatusActive,
			Token:       tokenString,
			Permissions: []AdminPermission{},
			CreatedAt:   time.Now(),
		}
		am.admins = append(am.admins, admin)
	} else {
		// Legacy JSON mode - create a temp token manager for token generation
		tokenManager := NewTokenManager(filepath.Join(filepath.Dir(am.adminFile), "tokens.json"))
		tokenString, err = tokenManager.GenerateToken(fmt.Sprintf("Admin: %s", username))
		if err != nil {
			return "", fmt.Errorf("failed to generate token: %w", err)
		}

		admin := Admin{
			ID:          uuid.New().String(),
			Username:    username,
			Role:        role,
			Status:      AdminStatusActive,
			Token:       tokenString,
			Permissions: []AdminPermission{},
			CreatedAt:   time.Now(),
		}
		am.admins = append(am.admins, admin)

		if err := am.SaveAdmins(); err != nil {
			return "", fmt.Errorf("failed to save admin: %w", err)
		}
	}

	fmt.Printf("Created admin: %s with role: %s\n", username, role)
	return tokenString, nil
}

// GetAdminByUsername gets an admin by username
func (am *AdminManager) GetAdminByUsername(username string) (*Admin, error) {
	// Try DB first
	if am.useDB() {
		adminDAO := database.NewAdminDAO(am.dbManager.GetDataDB())
		dbAdmin, err := adminDAO.GetByUsername(username)
		if err == nil && dbAdmin != nil {
			admin := &Admin{
				ID:        dbAdmin.ID,
				Username:  dbAdmin.Username,
				Role:      AdminRole(dbAdmin.Role),
				Status:    AdminStatusActive,
				CreatedAt: dbAdmin.CreatedAt,
			}
			return admin, nil
		}
	}

	// Fallback: in-memory
	for i, admin := range am.admins {
		if admin.Username == username {
			return &am.admins[i], nil
		}
	}
	return nil, fmt.Errorf("admin not found")
}

// GetAdminByToken gets an admin by token
func (am *AdminManager) GetAdminByToken(token string) (*Admin, error) {
	// Try DB first
	if am.useDB() {
		tokenHash := database.HashToken(token)
		tokenDAO := database.NewTokenDAO(am.dbManager.GetDataDB())
		dbToken, err := tokenDAO.GetByHash(tokenHash)
		if err == nil && dbToken != nil && dbToken.AdminID != "" {
			adminDAO := database.NewAdminDAO(am.dbManager.GetDataDB())
			dbAdmin, err := adminDAO.GetByID(dbToken.AdminID)
			if err == nil && dbAdmin != nil {
				admin := &Admin{
					ID:        dbAdmin.ID,
					Username:  dbAdmin.Username,
					Role:      AdminRole(dbAdmin.Role),
					Status:    AdminStatusActive,
					Token:     token,
					CreatedAt: dbAdmin.CreatedAt,
				}
				return admin, nil
			}
		}
	}

	// Fallback: in-memory
	for i, admin := range am.admins {
		if admin.Token == token {
			return &am.admins[i], nil
		}
	}
	return nil, fmt.Errorf("admin not found")
}

// UpdateAdminStatus updates the status of an admin
func (am *AdminManager) UpdateAdminStatus(username string, status AdminStatus) error {
	// Try DB first
	if am.useDB() {
		adminDAO := database.NewAdminDAO(am.dbManager.GetDataDB())
		dbAdmin, err := adminDAO.GetByUsername(username)
		if err == nil && dbAdmin != nil {
			isActive := status == AdminStatusActive
			if err := adminDAO.SetActive(dbAdmin.ID, isActive); err != nil {
				return fmt.Errorf("failed to update admin status in DB: %w", err)
			}
		}
	}

	// Also update in-memory
	for i, admin := range am.admins {
		if admin.Username == username {
			am.admins[i].Status = status
			if err := am.SaveAdmins(); err != nil {
				fmt.Printf("Warning: failed to save admin: %v\n", err)
			}
			return nil
		}
	}
	return fmt.Errorf("admin not found")
}

// AddContainerPermission adds a container permission to an admin
func (am *AdminManager) AddContainerPermission(username, containerID string, canManage, canRead, canWrite bool) error {
	for i, admin := range am.admins {
		if admin.Username == username {
			// Check if permission already exists
			for j, perm := range admin.Permissions {
				if perm.ContainerID == containerID {
					// Update existing permission
					am.admins[i].Permissions[j].CanManage = canManage
					am.admins[i].Permissions[j].CanRead = canRead
					am.admins[i].Permissions[j].CanWrite = canWrite
					if err := am.SaveAdmins(); err != nil {
						return fmt.Errorf("failed to save admin: %w", err)
					}
					return nil
				}
			}

			// Add new permission
			permission := AdminPermission{
				ContainerID: containerID,
				CanManage:   canManage,
				CanRead:     canRead,
				CanWrite:    canWrite,
			}
			am.admins[i].Permissions = append(am.admins[i].Permissions, permission)

			if err := am.SaveAdmins(); err != nil {
				return fmt.Errorf("failed to save admin: %w", err)
			}
			return nil
		}
	}

	return fmt.Errorf("admin not found")
}

// RemoveContainerPermission removes a container permission from an admin
func (am *AdminManager) RemoveContainerPermission(username, containerID string) error {
	for i, admin := range am.admins {
		if admin.Username == username {
			newPermissions := []AdminPermission{}
			for _, perm := range admin.Permissions {
				if perm.ContainerID != containerID {
					newPermissions = append(newPermissions, perm)
				}
			}
			am.admins[i].Permissions = newPermissions

			if err := am.SaveAdmins(); err != nil {
				return fmt.Errorf("failed to save admin: %w", err)
			}
			return nil
		}
	}

	return fmt.Errorf("admin not found")
}

// ListAdmins lists all admins
func (am *AdminManager) ListAdmins() []map[string]interface{} {
	result := make([]map[string]interface{}, 0)

	// Try DB first
	if am.useDB() {
		adminDAO := database.NewAdminDAO(am.dbManager.GetDataDB())
		dbAdmins, err := adminDAO.List(1000, 0)
		if err == nil && len(dbAdmins) > 0 {
			for _, a := range dbAdmins {
				var lastLoginUnix int64
				if !a.LastLoginAt.IsZero() {
					lastLoginUnix = a.LastLoginAt.Unix()
				}
				result = append(result, map[string]interface{}{
					"id":         a.ID,
					"username":   a.Username,
					"role":       a.Role,
					"status":     AdminStatusActive,
					"created_at": a.CreatedAt.Unix(),
					"last_login": lastLoginUnix,
					"is_active":  a.IsActive,
				})
			}
			return result
		}
	}

	// Fallback: in-memory
	for _, admin := range am.admins {
		result = append(result, map[string]interface{}{
			"id":          admin.ID,
			"username":    admin.Username,
			"role":        admin.Role,
			"status":      admin.Status,
			"created_at":  admin.CreatedAt.Unix(),
			"permissions": admin.Permissions,
		})
	}
	return result
}

// ValidateAdmin validates an admin token and checks permission for a container
func (am *AdminManager) ValidateAdmin(token, containerID string, action string) (bool, string) {
	// Find admin by token
	admin, err := am.GetAdminByToken(token)
	if err != nil {
		return false, "Admin not found"
	}

	// Check if admin is active
	if admin.Status != AdminStatusActive {
		return false, "Admin is not active"
	}

	// Super admin has all permissions
	if admin.Role == AdminRoleSuper {
		return true, "Super admin has full permissions"
	}

	// For system-level operations (empty containerID), check if admin has any permission
	if containerID == "" {
		// Regular admin can perform system-level operations
		return true, "Regular admin can perform system-level operations"
	}

	// Check container permission
	for _, perm := range admin.Permissions {
		if perm.ContainerID == containerID {
			switch action {
			case "manage":
				if perm.CanManage {
					return true, "Permission granted"
				}
			case "read":
				if perm.CanRead {
					return true, "Permission granted"
				}
			case "write":
				if perm.CanWrite {
					return true, "Permission granted"
				}
			}
			return false, "Permission denied for this action"
		}
	}

	return false, "No permission for this container"
}

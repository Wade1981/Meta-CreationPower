package elr

import (
	"database/sql"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"

	"elr.local/database"
)

type SandboxStore struct {
	db          *sql.DB
	dataDir     string
	sandboxDir  string
	mutex       sync.RWMutex
}

var (
	globalSandboxStore *SandboxStore
	storeMutex         sync.Mutex
)

func GetSandboxStore() *SandboxStore {
	storeMutex.Lock()
	defer storeMutex.Unlock()

	if globalSandboxStore == nil {
		globalSandboxStore = &SandboxStore{}
	}
	return globalSandboxStore
}

func InitSandboxStore(dataDir string) error {
	storeMutex.Lock()
	defer storeMutex.Unlock()

	if globalSandboxStore == nil {
		globalSandboxStore = &SandboxStore{}
	}

	return globalSandboxStore.Initialize(dataDir)
}

func (s *SandboxStore) Initialize(dataDir string) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()

	s.dataDir = dataDir
	s.sandboxDir = filepath.Join(dataDir, "sandboxes")

	if err := os.MkdirAll(s.sandboxDir, 0755); err != nil {
		return fmt.Errorf("failed to create sandbox directory: %v", err)
	}

	dbManager := database.GetDatabaseManager()
	if !dbManager.IsInitialized() {
		if err := dbManager.Initialize(dataDir); err != nil {
			return fmt.Errorf("failed to initialize database: %v", err)
		}
	}

	s.db = dbManager.GetDataDB()
	return nil
}

func (s *SandboxStore) CreateSandbox(sandboxID, name, containerID, status string) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()

	if s.db == nil {
		return fmt.Errorf("sandbox store is not initialized")
	}

	sandboxDir := filepath.Join(s.sandboxDir, sandboxID)
	if err := os.MkdirAll(sandboxDir, 0755); err != nil {
		return fmt.Errorf("failed to create sandbox directory: %v", err)
	}

	dao := database.NewSandboxDAO(s.db)
	sandbox := &database.Sandbox{
		ID:          sandboxID,
		Name:        name,
		ContainerID: containerID,
		Status:      status,
		CreatedAt:   time.Now(),
	}

	if err := dao.Create(sandbox); err != nil {
		return fmt.Errorf("failed to create sandbox in database: %v", err)
	}

	metaFile := filepath.Join(sandboxDir, "sandbox.json")
	meta := map[string]interface{}{
		"id":            sandboxID,
		"name":          name,
		"container_id":   containerID,
		"status":        status,
		"created_at":    time.Now().Format(time.RFC3339),
	}

	return writeJSON(metaFile, meta)
}

func (s *SandboxStore) GetSandbox(sandboxID string) (*database.Sandbox, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.GetByID(sandboxID)
}

func (s *SandboxStore) ListSandboxes() ([]*database.Sandbox, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.List(1000, 0)
}

func (s *SandboxStore) ListSandboxesByContainer(containerID string) ([]*database.Sandbox, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.ListByContainer(containerID)
}

func (s *SandboxStore) ListRunningSandboxes() ([]*database.Sandbox, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.ListByStatus("running")
}

func (s *SandboxStore) UpdateSandboxStatus(sandboxID, status string) error {
	if s.db == nil {
		return fmt.Errorf("sandbox store is not initialized")
	}

	dao := database.NewSandboxDAO(s.db)

	if err := dao.UpdateStatus(sandboxID, status); err != nil {
		return fmt.Errorf("failed to update sandbox status: %v", err)
	}

	metaFile := filepath.Join(s.sandboxDir, sandboxID, "sandbox.json")
	meta, err := readJSON(metaFile)
	if err != nil {
		return nil
	}

	meta["status"] = status
	return writeJSON(metaFile, meta)
}

func (s *SandboxStore) DeleteSandbox(sandboxID string) error {
	if s.db == nil {
		return fmt.Errorf("sandbox store is not initialized")
	}

	dao := database.NewSandboxDAO(s.db)

	if err := dao.Delete(sandboxID); err != nil {
		return fmt.Errorf("failed to delete sandbox from database: %v", err)
	}

	sandboxDir := filepath.Join(s.sandboxDir, sandboxID)
	return os.RemoveAll(sandboxDir)
}

func (s *SandboxStore) CreateContainer(containerID, name, image, status string, cpuLimit, memoryLimit, diskLimit int64) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()

	dao := database.NewContainerDAO(s.db)
	container := &database.Container{
		ID:            containerID,
		Name:          name,
		Image:         image,
		Status:        status,
		CPULimit:      cpuLimit,
		MemoryLimit:   memoryLimit,
		DiskLimit:     diskLimit,
		CreatedAt:     time.Now(),
	}

	return dao.Create(container)
}

func (s *SandboxStore) GetContainer(containerID string) (*database.Container, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.GetByID(containerID)
}

func (s *SandboxStore) ListContainers() ([]*database.Container, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.List(1000, 0)
}

func (s *SandboxStore) ListContainersByStatus(status string) ([]*database.Container, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.ListByStatus(status)
}

func (s *SandboxStore) ListRunningContainers() ([]*database.Container, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.ListRunning()
}

func (s *SandboxStore) UpdateContainerStatus(containerID, status string) error {
	dao := database.NewContainerDAO(s.db)
	return dao.UpdateStatus(containerID, status)
}

func (s *SandboxStore) DeleteContainer(containerID string) error {
	dao := database.NewContainerDAO(s.db)
	return dao.Delete(containerID)
}

func (s *SandboxStore) CreateSandboxContainerMapping(sandboxID, containerID string) error {
	if s.db == nil {
		return fmt.Errorf("sandbox store is not initialized")
	}

	dao := database.NewSandboxDAO(s.db)
	return dao.CreateMapping(sandboxID, containerID)
}

func (s *SandboxStore) GetContainerIDBySandbox(sandboxID string) (string, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.GetMapping(sandboxID)
}

func (s *SandboxStore) ContainerExists(containerID string) (bool, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.Exists(containerID)
}

func (s *SandboxStore) SandboxExists(sandboxID string) (bool, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.Exists(sandboxID)
}

func (s *SandboxStore) CountContainers() (int, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.Count()
}

func (s *SandboxStore) CountSandboxes() (int, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.Count()
}

func (s *SandboxStore) CountSandboxesByContainer(containerID string) (int, error) {
	dao := database.NewSandboxDAO(s.db)
	return dao.CountByContainer(containerID)
}

func (s *SandboxStore) CountContainersByStatus(status string) (int, error) {
	dao := database.NewContainerDAO(s.db)
	return dao.CountByStatus(status)
}
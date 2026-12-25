package main

import (
	"log"
	"os"
	"os/signal"
	"strconv"
	"syscall"

	"github.com/gofiber/contrib/websocket"
	"github.com/gofiber/fiber/v2"
	"github.com/gofiber/fiber/v2/middleware/cors"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/dispatcher"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/hub"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/jru"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/physics"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/protocol"
	"github.com/raminfathi/railvigil/go-vital-engine/internal/sifa"
)

func main() {
	dbPath := os.Getenv("RAILVIGIL_DB_PATH")
	if dbPath == "" {
		dbPath = "railvigil_jru.db"
	}
	port := os.Getenv("RAILVIGIL_PORT")
	if port == "" {
		port = "8080"
	}

	jruRec, err := jru.NewRecorder(dbPath)
	if err != nil {
		log.Fatalf("failed to open JRU SQLite (%s): %v", dbPath, err)
	}
	defer jruRec.Close()

	sifaEng := sifa.NewEngine(sifa.DefaultConfig())
	physSim := physics.NewSimulator("REGIONAL_EMU", 110.0)
	disp := dispatcher.NewFromEnv()
	wsHub := hub.New(sifaEng, physSim, jruRec, disp)

	stop := make(chan struct{})
	go wsHub.RunLoop(stop)

	app := fiber.New(fiber.Config{DisableStartupMessage: true})
	app.Use(cors.New(cors.Config{AllowOrigins: "*"}))

	app.Get("/api/health", func(c *fiber.Ctx) error {
		return c.JSON(fiber.Map{
			"status":     "ok",
			"engine":     "go-vital-sifa",
			"jru_events": jruRec.Count(),
			"metrics":    "/metrics",
		})
	})

	app.Get("/metrics", func(c *fiber.Ctx) error {
		c.Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		return c.SendString(wsHub.RenderPrometheusMetrics())
	})

	app.Get("/api/jru/events", func(c *fiber.Ctx) error {
		limit, _ := strconv.Atoi(c.Query("limit", "100"))
		events, err := jruRec.ListEvents(limit)
		if err != nil {
			return c.Status(500).JSON(fiber.Map{"error": err.Error()})
		}
		return c.JSON(events)
	})

	app.Get("/api/jru/verify", func(c *fiber.Ctx) error {
		res, err := jruRec.VerifyChain()
		if err != nil {
			return c.Status(500).JSON(fiber.Map{"error": err.Error()})
		}
		return c.JSON(res)
	})

	app.Get("/api/jru/export", func(c *fiber.Ctx) error {
		format := c.Query("format", "csv")
		if format == "json" {
			events, err := jruRec.ListEvents(1000)
			if err != nil {
				return c.Status(500).JSON(fiber.Map{"error": err.Error()})
			}
			c.Set("Content-Disposition", `attachment; filename="railvigil_jru.json"`)
			return c.JSON(events)
		}
		csvStr, err := jruRec.ExportCSV()
		if err != nil {
			return c.Status(500).JSON(fiber.Map{"error": err.Error()})
		}
		c.Set("Content-Type", "text/csv")
		c.Set("Content-Disposition", `attachment; filename="railvigil_jru.csv"`)
		return c.SendString(csvStr)
	})

	app.Get("/api/profiles", func(c *fiber.Ctx) error {
		list, err := jruRec.ListDriverProfiles()
		if err != nil {
			return c.Status(500).JSON(fiber.Map{"error": err.Error()})
		}
		return c.JSON(list)
	})

	app.Post("/api/profiles", func(c *fiber.Ctx) error {
		var rec protocol.DriverProfileRecord
		if err := c.BodyParser(&rec); err != nil {
			return c.Status(400).JSON(fiber.Map{"error": err.Error()})
		}
		if err := jruRec.UpsertDriverProfile(rec); err != nil {
			return c.Status(500).JSON(fiber.Map{"error": err.Error()})
		}
		return c.JSON(fiber.Map{"status": "saved"})
	})

	app.Use("/ws", func(c *fiber.Ctx) error {
		if websocket.IsWebSocketUpgrade(c) {
			return c.Next()
		}
		return fiber.ErrUpgradeRequired
	})
	app.Get("/ws/cab", websocket.New(wsHub.HandleCabWS))
	app.Get("/ws/perception", websocket.New(wsHub.HandlePerceptionWS))

	go func() {
		log.Printf("[RailVigil] Go Vital Safety Engine listening on :%s (JRU DB: %s)", port, dbPath)
		if err := app.Listen(":" + port); err != nil {
			log.Printf("server stopped: %v", err)
		}
	}()

	sig := make(chan os.Signal, 1)
	signal.Notify(sig, syscall.SIGINT, syscall.SIGTERM)
	<-sig
	close(stop)
	_ = app.Shutdown()
}

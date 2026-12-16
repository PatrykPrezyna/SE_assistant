// The products the team compares the system with. The activity Benchmark
// competitive products reads and changes this file in place. Edits by hand
// are kept.
package CompetitiveBenchmarking {
    private import ScalarValues::*;

    abstract part def CompetingProduct {
        doc /* A product the team competes with, or that a customer would use instead. */
        attribute lesson : String;
    }

    part def TeslaPowerwall3 :> CompetingProduct {
        doc /* 13.5 kWh, 11.5 kW continuous, integrated solar inverter, whole-home backup. */
        attribute :>> lesson = "Integrated hybrid inverter reduces installation cost; whole-home backup is a market expectation.";
    }

    part def EnphaseIQBattery5P :> CompetingProduct {
        doc /* 5 kWh modular, AC-coupled microinverters, 3.84 kW. */
        attribute :>> lesson = "Modularity lets customers start small and grow; AC coupling eases retrofits.";
    }

    part def LGRESUPrime10H :> CompetingProduct {
        doc /* 9.6 kWh, DC-coupled, needs separate inverter. */
        attribute :>> lesson = "A separate inverter adds installation time; a gap we fill with an integrated inverter.";
    }

    part def SonnenBatterie10 :> CompetingProduct {
        doc /* 5.5-22 kWh, strong in Germany, virtual power plant community. */
        attribute :>> lesson = "Virtual power plant and community programs add value beyond self-consumption.";
    }

    part def GasolineGenerator :> CompetingProduct {
        doc /* Standby generator for backup only. */
        attribute :>> lesson = "Backup only, noisy and needs fuel; a gap we fill with silent, instant backup.";
    }
}

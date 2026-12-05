"""Client enum values (mage_g, BCUS98110 1.00) used by the game data extractors.

Generated with `enumvalues.py --python <mage_g.elf> <regex>` (one block per
enum below; the comment after each entry is the code that registers it).
Where registration sites disagree the value most sites agree on is used and
the others are listed as CONFLICT; names no shape matched are commented out.
Regenerate a block rather than editing values by hand.

Enums confirmed elsewhere and kept as they were (see the extractors that
first used them): FactionType Green 0, Black 1, Red 2 (to-string 0x17dbe0);
zGame GameType
64/128/256/FactionExercise/Training = 0..4 (0xba408, to-string 0x18092c).
"""

FACTION = {'FactionTypeGreen': 0, 'FactionTypeBlack': 1, 'FactionTypeRed': 2}  # 0x17dbe0
# Patch 2.12 adds a vehicles faction per PMC (FactionType parse table at
# mage_g 0x135d88: GreenVehicles 4, BlackVehicles 5, RedVehicles 6; the base
# PMCs keep 0-2). Vehicle items are tagged with them; they belong to the PMC
# they name.
FACTION_VEHICLES = {'FactionTypeGreenVehicles': 4, 'FactionTypeBlackVehicles': 5, 'FactionTypeRedVehicles': 6}
# CharacterClassType, the same in both builds: enumvalues.py finds MAG 21,
# MagTraining 22 at 1.00's parse-table entries (@0x17f2b0, @0x17f3c8) and
# 2.12's registration (@0x136488, @0x1365f0). 1.00's to-string (0x17dc78)
# switches on value + 1 (addi at 0x17dc74; None = -1), which was once misread
# as MAG 22, so every soldier was sent as MagTraining until 2026-10-28.
CHARACTER_CLASS = {'CharacterClassTypeMAG': 21, 'CharacterClassTypeMagTraining': 22}
GAME_TYPE = {'GameType64': 0, 'GameType128': 1, 'GameType256': 2, 'GameTypeFactionExercise': 3,
             'GameTypeTraining': 4}  # 0xba408 / 0x18092c


ITEM_SLOT = {
    'kItemSlotNone': -1,  # @0x578e20
    'kItemSlotPrimary': 0,  # @0x578e40
    'kItemSlotBackup': 1,  # @0x578ecc
    'kItemSlotSwipe': 2,  # @0x57903c
    'kItemSlotHeavy': 3,  # @0x578f44
    'kItemSlotGear1': 4,  # @0x578f80
    'kItemSlotGear2': 5,  # @0x578fa0
    'kItemSlotPDA': 6,  # @0x579074
    'kItemSlotC4': 7,  # @0x579094
    'kItemSlotSatchel': 8,  # @0x5790b0
    'kItemSlotParachute': 9,  # @0x579058
    'kItemSlotApparelHead': 10,  # @0x578fd8
    'kItemSlotApparelFace': 11,  # @0x578ffc
    'kItemSlotArmor': 12,  # @0x578fbc
    'kItemSlotUniform': 13,  # @0x579018
    'kItemSlotPrimarySight': 14,  # @0x578e94
    'kItemSlotPrimaryMagazine': 15,  # @0x578e78
    'kItemSlotPrimaryFirepoint': 16,  # @0x578e5c
    'kItemSlotPrimaryUnderbarrel': 17,  # @0x578eb0
    'kItemSlotBackupSight': 18,  # @0x578f04
    'kItemSlotBackupMagazine': 19,  # @0x578ee8
    'kItemSlotBackupFirepoint': 20,  # @0x578f28
    'kItemSlotHeavySight': 21,  # @0x578f64
}

ITEM_TYPE = {
    'kWeapon': 0,  # @0x4ad7a0
    'kSimpleItem': 1,  # @0x4ad834
    'kAttachmentItem': 2,  # @0x4ad8c4
    'kActiveItem': 3,  # @0x4ad8d4
    'kPassiveItem': 4,  # @0x4ad8e4
    'kArmorItem': 5,  # @0x4ad930
    'kUniformItem': 6,  # @0x4ad9b4
}

SIMPLE_ITEM_TYPE = {
    'kSimpleItemDefault': 0,  # @0x4add4c
    'kSimpleItemApparel': 1,  # @0x4adddc
    'kSimpleItemParachute': 2,  # @0x4ade6c
}

ACTIVE_ITEM_TYPE = {
    'kActiveItemMedkit': 0,  # @0x4ad564, 0x578cb0
    'kActiveItemRepairkit': 1,  # @0x4ad5f4, 0x578ccc
    'kActiveItemFirstAidPack': 2,  # @0x4ad684, 0x578ce8
    'kActiveItemTurretScrambler': 3,  # @0x4ad694, 0x578d04
    'kActiveItemHeavyAmmoPack': 4,  # @0x4ad6e0, 0x578d20
}

PASSIVE_ITEM_TYPE = {
    'kPassiveItemMotionTracker': 0,  # @0x4adaa8, 0x578d3c
    'kPassiveItemAcousticLocator': 1,  # @0x4adb4c, 0x578d5c
    'kPassiveItemSatelliteJammer': 2,  # @0x4adb94, 0x578d78
    'kPassiveItemExplosiveDetector': 3,  # @0x4adc1c, 0x578d94
    'kPassiveItemLightAmmoPack': 4,  # @0x4adca4, 0x578db0
}

ATTACH_TYPE = {
    'kAttachTypeLauncher': 1,  # @0x49c4c8
    'kAttachTypeSight': 2,  # @0x49c368
    'kAttachTypeSuppressor': 3,  # @0x49c3ac
    'kAttachTypeLaser': 4,  # @0x49c400
    'kAttachTypeBipod': 5,  # @0x49c494
    'kAttachTypeForwardGrip': 6,  # @0x49c4a8
    'kAttachTypeExtendedMagazine': 7,  # @0x49c4b8
    'kAttachTypeSkill': 9,  # @0x49c510
}

CHAR_ATTACH_TYPE = {
    'kCharAttachTypeDefault': 0,  # @0x4acea4
    'kCharAttachTypePrimary': 1,  # @0x4aceb8
    'kCharAttachTypeBackup': 2,  # @0x4acf40
    'kCharAttachTypeHeavy': 3,  # @0x4acfc4
    'kCharAttachTypeHeavyAmmoPack': 4,  # @0x4ad05c
    'kCharAttachTypeParachute': 5,  # @0x4ad06c
    'kCharAttachTypeApparelHead': 6,  # @0x4ad07c
    'kCharAttachTypeApparelFace': 7,  # @0x4ad08c
    'kCharAttachTypePassiveGear1': 8,  # @0x4ad09c
    'kCharAttachTypePassiveGear2': 9,  # @0x4ad0ac
    'kCharAttachTypePassiveHeavy': 10,  # @0x4ad0bc
    'kCharAttachTypeKnife': 11,  # @0x4ad108
}

SELECTION_MENU_SLOT = {
    'kSelectionMenuSlotWeapons': 0,  # @0x4ad11c
    'kSelectionMenuSlotEquipment': 1,  # @0x4ad170
    'kSelectionMenuSlotNone': 2,  # @0x4ad1f4
}

ARMORY_SLOT = {
    'kArmorySlotDefault': 0,  # @0x49ccfc
    'kArmorySlotPrimary': 1,  # @0x49cd54
    'kArmorySlotBackup': 2,  # @0x49cd64
    'kArmorySlotHeavy': 3,  # @0x49cdac
}

WEAPON_CATEGORY = {
    'kWepCategoryAssaultRifle': 1,  # @0xc91d4, 0x49d148
    'kWepCategoryGrenade': 2,  # @0xc91f0, 0x49d158
    'kWepCategoryGrenadeLauncher': 3,  # @0xc920c, 0x49d168
    'kWepCategoryKnife': 4,  # @0xc9228, 0x49d178
    'kWepCategoryMelee': 5,  # @0x49d18c
    'kWepCategoryMachineGun': 6,  # @0xc9244, 0x49d1e8
    'kWepCategoryRocketLauncher': 7,  # @0xc92bc, 0x49d2dc
    'kWepCategoryShotgun': 8,  # @0xc92d8, 0x49d2ec
    'kWepCategorySideArm': 9,  # @0xc92f4, 0x49d2fc
    'kWepCategorySniperRifle': 10,  # @0xc9310, 0x49d30c
    'kWepCategorySubMachineGun': 11,  # @0xc932c, 0x49d31c
    'kWepCategoryTurretGun': 12,  # @0xc9348, 0x49d32c
    'kWepCategoryTurretRocket': 13,  # @0xc9364, 0x49d33c
    'kWepCategoryVehicleWeapon': 14,  # @0xc9380, 0x49d34c
    'kWepCategoryAntiTankMine': 15,  # @0xc9260, 0x49d234
    'kWepCategoryClaymoreMine': 16,  # @0xc927c, 0x49d2bc
    'kWepCategoryRemoteMine': 17,  # @0xc929c, 0x49d2cc
}

SKIN_TONE = {
    'kSkinToneWhite': 0,  # @0x3f5d50, 0x3f754c
    'kSkinToneTan': 1,  # @0x3f5dfc, 0x3f782c
    'kSkinToneBlack': 2,  # @0x3f5eac, 0x3f7b40
}

SPAWN_POINT_TYPE = {
    'SpawnPointBasic': 0,  # @0x40a2a4
    'SpawnPointHALO': 1,  # @0x40a2b4
    'SpawnPointNaval': 2,  # @0x40a2c4
    'SpawnPointAPC': 3,  # @0x40a2d4
    'SpawnPointHelo': 4,  # @0x40a2e4
    'SpawnPointLALODropZone': 5,  # @0x40a2f4
    'SpawnPointBeachhead': 6,  # @0x40a308
    'SpawnPointMotorPool': 7,  # @0x40a3bc
    'SpawnPointFieldHospital': 8,  # @0x40a4d0, 0x40b034
    'SpawnPointEscortVehicle': 9,  # @0x40a640, 0x40aebc
}

SPAWN_POINT_USER_CLASS = {
    'SpawnPointUserPlayer': 0,  # @0x40a66c
    'SpawnPointUserVehicle': 1,  # @0x40a7e0, 0x40ab84
}

SPAWN_POINT_CATEGORY = {
    'SpawnPointCategoryInsertion': 0,  # @0x40a80c
    'SpawnPointCategoryAlternate': 1,  # @0x40a990, 0x40ace4
    'SpawnPointCategoryForward': 2,  # @0x40a9b8
}

OBJECTIVE_TYPE = {
    'kObjectiveTypeInvalid': 0,  # @0x579cd0
    'kObjectiveTypeDemolitionStructural': 1,  # @0x579cec
    'kObjectiveTypeDemolitionCombat': 2,  # @0x579d08
    'kObjectiveTypePickup': 3,  # @0x579d24
    'kObjectiveTypeEscortPlayer': 4,  # @0x579d40
    'kObjectiveTypeEscortVehicle': 5,  # @0x579d5c
    'kObjectiveTypeSecureAndHold': 6,  # @0x579d78
    'kObjectiveTypeActivation': 7,  # @0x579d94
    'kObjectiveTypeDestroy': 8,  # @0x579db8
    'kObjectiveTypeControlPoint': 9,  # @0x579dd4
    'kObjectiveTypeArrival': 10,  # @0x579df8
    'kObjectiveTypeCommandControlPoint': 11,  # @0x579e14
}

OBJECTIVE_SUBTYPE = {
    'kObjectiveSubTypeInvalid': 0,  # @0x41f1ec
    'kObjectiveSubTypeHeloLZ': 1,  # @0x41f30c
    'kObjectiveSubTypeLaloDZ': 2,  # @0x41f2fc
    'kObjectiveSubTypeDefensiveEmplacement': 3,  # @0x41f248
    'kObjectiveSubTypeBridge': 4,  # @0x41f31c
    'kObjectiveSubTypeFortification': 5,  # @0x41f32c
    'kObjectiveSubTypeEnvironmentalHazards': 6,  # @0x41f378
    'kObjectiveSubTypeGate': 7,  # @0x41f388
    'kObjectiveSubTypeMortar': 8,  # @0x41f398
    'kObjectiveSubTypeLauncher': 9,  # @0x41f428
    'kObjectiveSubTypeArtillery': 10,  # @0x41f438
    'kObjectiveSubTypeSensorNetwork': 11,  # @0x41f448
    'kObjectiveSubTypeGeneric': 12,  # @0x41f458
    'kObjectiveSubTypeAntiAircraft': 13,  # @0x41f468, 0x579fa4
    'kObjectiveSubTypeMotorPool': 14,  # @0x41f478, 0x579fc8
}

OBJECTIVE_CATEGORY = {
    'ObjectivePrimary': 0,  # @0x41f574
    'ObjectivePrimarySub': 1,  # @0x41f5c8
    'ObjectiveSecondaryStrategic': 2,  # @0x41f64c
    'ObjectiveSecondaryTactical': 3,  # @0x41f6e4
    'ObjectiveTertiary': 4,  # @0x41f6f4
}

OBJECTIVE_FSP_TYPE = {
    'ObjectiveFSPDefensive': 0,  # @0x41f48c
    'ObjectiveFSPOffensive': 1,  # @0x41f4e0
}

OBJECTIVE_INITIAL_STATE = {
    'ObjectiveInitialActiveStateDeactivated': 0,  # @0x41f744
    'ObjectiveInitialActiveStateCompleted': 1,  # @0x41f7e4
    'ObjectiveInitialActiveStateInactive': 2,  # @0x41f830
    'ObjectiveInitialActiveStateLocked': 3,  # @0x41f87c
    'ObjectiveInitialActiveStateNeutral': 4,  # 2.12 only: after Locked in its strings; Interdiction and Escalation levels use it
}

OBJECTIVE_STATE = {
    'kObjectiveStateInvalid': -1,  # @0x57a078
    'kObjectiveStateInactive': 0,  # @0x57a098
    'kObjectiveStateDeactivated': 1,  # @0x57a0b8
    'kObjectiveStateActivating': 2,  # @0x57a0d4
    'kObjectiveStateActivated': 3,  # @0x57a0f0
    'kObjectiveStateDeactivating': 4,  # @0x57a10c
    'kObjectiveStateRepairing': 5,  # @0x57a128
    'kObjectiveStateRepaired': 6,  # @0x57a144
    'kObjectiveStateCompleted': 7,  # @0x57a168
    'kObjectiveStateFailed': 8,  # @0x57a184
    'kObjectiveStateLocked': 9,  # @0x57a1a8
    'kObjectiveStateRetaking': 10,  # @0x57a1c4
    'kObjectiveStateRetaken': 11,  # @0x57a1e8
    'kObjectiveStateCancelRetaken': 12,  # @0x57a204
    # 'kObjectiveStateNumStates': ?  (no registration shape matched)
}

OBJECTIVE_GEAR_ITEM = {
    'ObjectiveGearItemPDA': 6,  # @0x41fc38
    'ObjectiveGearItemC4': 7,  # @0x41fc84
    'ObjectiveGearItemNone': 22,  # @0x41fbdc
}

OBJECTIVE_ANIMATION = {
    'ObjectiveAnimationBomb': 0,  # @0x41faf4
    'ObjectiveAnimationPDA': 1,  # @0x41fb90
}

OBJECTIVE_MESSAGE_TARGET = {
    'kTarget_Default': 0,  # @0x41fd10
    'kTarget_Assigned': 1,  # @0x41fda8
    'kTarget_Squad': 2,  # @0x41fdb8
    'kTarget_Platoon': 3,  # @0x41fe04
    'kTarget_All': 4,  # @0x41fe58
}

OBJECTIVE_TRIGGER_TYPE = {
    'ObjectiveTriggerNone': 0,  # @0xe18a7c, 0xe198cc
    'ObjectiveTriggerActivation': 1,  # @0xe18b30, 0xe197a4
    'ObjectiveTriggerRepair': 2,  # @0xe18cf0, 0xe195e4
    'ObjectiveTriggerActivationAndRepair': 3,  # @0xe18df8, 0xe192fc
    'ObjectiveTriggerDamage': 4,  # @0xe18e20
    'ObjectiveTriggerAirstrike': 5,  # @0xe18f28, 0xe1919c
    'ObjectiveTriggerVehicleArrival': 6,  # @0xe19030, 0xe19470
}

SQUAD = {
    'kSquadAlpha': 0,  # @0x4202b4
    'kSquadBravo': 1,  # @0x420304
    'kSquadCharlie': 2,  # @0x420394
    'kSquadDelta': 3,  # @0x4203e0
}

SQUAD_OBJECTIVE_ORDER = {
    'kTakeObjective': 0,  # @0x4201c8
    'kHoldObjective': 1,  # @0x420268
}

CHAR_STAT = {
    'kCharStatNone': 0,  # @0x8f853c, 0x8f86a4, 0x8f9738
    'kCharStatTotalExperience': 1,  # @0xb3128, 0x8f8560
    'kCharStatBattleExperience': 2,  # @0xb314c, 0x8f8578
    'kCharStatFRAGOBonusPoints': 3,  # @0xb316c, 0x8f8588
    'kCharStatVictoryBonus': 4,  # @0xb3190, 0x8f8598
    'kCharStatRibbonCount': 5,  # @0x8f85a8
    'kCharStatDirectiveBonus': 6,  # @0xb31b4, 0x8f85b8
    'kCharStatLeadershipPoints': 7,  # @0xb31d8, 0x8f85c8
    'kCharStatShadowWarBonus': 8,  # @0x8f85d8
    'kCharStatVeteranLevelBonus': 9,  # @0x8f85e8
    'kCharStatEnemiesKilled': 10,  # @0x8f85f8
    'kCharStatAssists': 11,  # @0x8f872c, 0x8f95c8  CONFLICT: 59@0x8f93a8
    'kCharStatDeaths': 12,  # @0x8f8768
    'kCharStatSuicides': 13,  # @0x8f8780
    'kCharStatFriendliesKilled': 14,  # @0x8f8790
    'kCharStatKillStreakMax': 15,  # @0x8f87a0
    'kCharStatLongDistanceKills': 16,  # @0x8f87b0
    'kCharStatParatroopersKilled': 17,  # @0x8f87c0
    'kCharStatEnemyVehiclesDestroyed': 18,  # @0x8f87d0
    'kCharStatEscortVehiclesDestroyed': 19,  # @0x8f87e0
    'kCharStatEnemyTurretsDestroyed': 20,  # @0x8f87f0
    'kCharStatFriendlyVehiclesDestroyed': 21,  # @0x8f8800
    'kCharStatHeadshotKills': 22,  # @0x8f8810
    'kCharStatEnemyHelicoptersDestroyed': 23,  # @0x8f8820
    'kCharStatFinishingMoves': 24,  # @0x8f8830
    'kCharStatPoisonGasKills': 25,  # @0x8f8840
    'kCharStatKillDeathRatio': 26,  # @0x8f8850
    'kCharStatFieldSupportsKilled': 27,  # @0x8f892c, 0x8f9458  CONFLICT: 74@0x8f9390
    'kCharStatRapidAssaultsKilled': 28,  # @0x8f8968
    'kCharStatSnipersKilled': 29,  # @0x8f8980
    'kCharStatDirectActionsKilled': 30,  # @0x8f8990
    'kCharStatCommandoesKilled': 31,  # @0x8f89a0
    'kCharStatAmountHealedOther': 32,  # @0x8f89b0
    'kCharStatAmountHealedSelf': 33,  # @0x8f89c0
    'kCharStatResuscitations': 34,  # @0x8f89d0
    'kCharStatRepairUnits': 35,  # @0x8f89e0
    'kCharStatVehiclesRepaired': 36,  # @0x8f89f0
    'kCharStatPrimaryObjectivesActivated': 37,  # @0x8f8a00
    'kCharStatPrimaryObjectivesSecured': 38,  # @0x8f8a10
    'kCharStatPrimaryObjectivesCompleted': 39,  # @0x8f8a20
    'kCharStatSecondaryObjectivesCompleted': 40,  # @0x8f8a30
    'kCharStatTaggedObjectivesCompleted': 41,  # @0x8f8a40
    'kCharStatDefensiveEmplacementsDestroyed': 42,  # @0x8f8a50
    'kCharStatDefensiveEmplacementsRepaired': 43,  # @0x8f8a60
    'kCharStatBridgesDestroyed': 44,  # @0x8f8a70
    'kCharStatBridgesRepaired': 45,  # @0x8f8a80
    'kCharStatFortificationsDestroyed': 46,  # @0x8f8a90
    'kCharStatFortificationsRepaired': 47,  # @0x8f8aa0
    'kCharStatGatesDestroyed': 48,  # @0x8f8ab0
    'kCharStatGatesRepaired': 49,  # @0x8f8ac0
    'kCharStatMortarsDestroyed': 50,  # @0x8f8ad0
    'kCharStatMortarsRepaired': 51,  # @0x8f8ae0
    'kCharStatSensorNetworksDestroyed': 52,  # @0x8f8af0
    'kCharStatSensorNetworksRepaired': 53,  # @0x8f8b00
    'kCharStatAntiAircraftDestroyed': 54,  # @0x8f8b10
    'kCharStatAntiAircraftRepaired': 55,  # @0x8f8b20
    'kCharStatMotorPoolsDestroyed': 56,  # @0x8f8b30
    'kCharStatMotorPoolsRepaired': 57,  # @0x8f8b40
    'kCharStatEscortVehiclesCaptured': 58,  # @0x8f8b50
    'kCharStatEscortVehiclesDelivered': 59,  # @0x8f8c1c, 0x8f9a18  CONFLICT: 105@0x8f9378
    'kCharStatChargesPlanted': 60,  # @0x8f8c58
    'kCharStatChargesDetonated': 61,  # @0x8f8c70
    'kCharStatChargesDefused': 62,  # @0x8f8c80
    'kCharStatMinesDeployed': 63,  # @0x8f8c90
    'kCharStatMinesDisarmed': 64,  # @0x8f8ca0
    'kCharStatTimePlayedSec': 65,  # @0x8f8dc0
    'kCharStatBattlesCompleted': 66,  # @0x8f8dd0
    'kCharStatWinsAsAttacker': 67,  # @0x8f8de0
    'kCharStatWinsAsDefender': 68,  # @0x8f8df0
    'kCharStatLossesAsAttacker': 69,  # @0x8f8e00
    'kCharStatLossesAsDefender': 70,  # @0x8f8e10
    'kCharStatMajorVictories': 71,  # @0x8f8e20
    'kCharStatMinorVictories': 72,  # @0x8f8e30
    'kCharStatMajorDefeats': 73,  # @0x8f8e40
    'kCharStatMinorDefeats': 74,  # @0x8f8f0c, 0x8f98a8  CONFLICT: 106@0x8f9360
    'kCharStatWinsAsSquadLeader': 75,  # @0x8f8f48
    'kCharStatLossesAsSquadLeader': 76,  # @0x8f8f60
    'kCharStatWinsAsPlatoonLeader': 77,  # @0x8f8f70
    'kCharStatLossesAsPlatoonLeader': 78,  # @0x8f8f80
    'kCharStatWinsAsTeamLeader': 79,  # @0x8f8f90
    'kCharStatLossesAsTeamLeader': 80,  # @0x8f8fa0
    'kCharStatFirstPlaceMVP': 81,  # @0x8f8fb0
    'kCharStatSecondPlaceMVP': 82,  # @0x8f8fc0
    'kCharStatThirdPlaceMVP': 83,  # @0x8f8fd0
    'kCharStatSquadMVP': 84,  # @0x8f8fe0
    'kCharStatSpawnCount': 85,  # @0x8f8ff0
    'kCharStatCombatDrops': 86,  # @0x8f9000
    'kCharStatDirectiveMatchesWon': 87,  # @0x8f9010
    'kCharStatAirStrikeOrders': 88,  # @0x8f9020
    'kCharStatAirStrikeKills': 89,  # @0x8f9030
    'kCharStatMortarBombardmentOrders': 90,  # @0x8f9040
    'kCharStatMortarBombardmentKills': 91,  # @0x8f9050
    'kCharStatPrecisionAirStrikeOrders': 92,  # @0x8f9060
    'kCharStatSurveillanceUAVOrders': 93,  # @0x8f9070
    'kCharStatSensorNetworkOrders': 94,  # @0x8f9080
    'kCharStatSignalJammingOrders': 95,  # @0x8f9090
    'kCharStatCommsJammingOrders': 96,  # @0x8f90a0
    'kCharStatRapidResupplyOrders': 97,  # @0x8f90b0
    'kCharStatSatelliteSweepOrders': 98,  # @0x8f90c0
    'kCharStatTacticalStrikeOrders': 99,  # @0x8f90d0
    'kCharStatBlockadeOrders': 100,  # @0x8f90e0
    'kCharStatStrategicChargeOrders': 101,  # @0x8f90f0
    'kCharStatRapidDeploymentOrders': 102,  # @0x8f9100
    'kCharStatSupplyLineStrikeOrders': 103,  # @0x8f9110
    'kCharStatGasBombardmentOrders': 104,  # @0x8f9120
    'kCharStatStrafingRunOrders': 105,  # @0x8f91ec, 0x8f9d08  CONFLICT: None@0x8f82e0, 106@0x8f9348
    'kCharStatGuidedArtilleryOrders': 106,  # @0x8f92e4, 0x8f9330, 0x8f9b88
    'kCharStatAssaultRifleKills': 107,  # @0x8f8cb0
    'kCharStatGrenadeKills': 108,  # @0x8f8cc0
    'kCharStatGrenadeLauncherKills': 109,  # @0x8f8cd0
    'kCharStatKnifeKills': 110,  # @0x8f8ce0
    'kCharStatMachineGunKills': 111,  # @0x8f8cf0
    'kCharStatClaymoreMineKills': 112,  # @0x8f8d00
    'kCharStatAntiTankMineKills': 113,  # @0x8f8d10
    'kCharStatRemoteMineKills': 114,  # @0x8f8d20
    'kCharStatRocketLauncherKills': 115,  # @0x8f8d30
    'kCharStatShotgunKills': 116,  # @0x8f8d40
    'kCharStatSideArmKills': 117,  # @0x8f8d50
    'kCharStatSniperRifleKills': 118,  # @0x8f8d60
    'kCharStatSubMachineGunKills': 119,  # @0x8f8d70
    'kCharStatTurretGunKills': 120,  # @0x8f8d80
    'kCharStatTurretRocketKills': 121,  # @0x8f8d90
    'kCharStatVehicleKills': 122,  # @0x8f8da0
    'kCharStatVehicleWeaponKills': 123,  # @0x8f8db0
}

STAT_UPDATE = {
    'kStatUpdateNone': 0,  # @0x8dc674, 0x8dd66c
    'kStatUpdateAdd': 1,  # @0x8dc784, 0x8dd4f4
    'kStatUpdateMax': 2,  # @0x8dc8a8, 0x8dce94
    'kStatUpdateCustom': 3,  # @0x8dc8d0
}

STAT_DISPLAY = {
    'kStatDisplayNone': 0,  # @0x8dca68, 0x8dd00c
    'kStatDisplayInt': 1,  # @0x8dcb88, 0x8dd144
    'kStatDisplayFloat': 2,  # @0x8dcca8, 0x8dd308
    'kStatDisplayTime': 3,  # @0x8dccd0
    'kStatDisplayPercent': 4,  # @0x8dcd60
}

TROPHY = {
    'kTrophyKillHistoryStrategicStrike': 1,  # @0x8b9384
    'kTrophyOpEqual': 1,  # @0x8b90e8, 0x8b9694
    'kTrophyPlayerStatusBlind': 1,  # @0x8b9300, 0x8b9b34
    'kTrophyKillHistoryVehicleOccupant': 2,  # @0x8b94d0, 0x8b9968
    'kTrophyOpGreaterEqual': 2,  # @0x8b911c
    'kTrophyPlayerStatusGassed': 2,  # @0x8b932c
    'kTrophyTestInGameStat': 2,  # @0x8b8cd0
    'kTrophyOpStackPush': 3,  # @0x8b9168
    'kTrophyTestRibbonCount': 3,  # @0x8b8e60, 0x8b97cc
    'kTrophyTestHasMedal': 4,  # @0x8b8e88
    'kTrophyTestKillHistory': 5,  # @0x8b8ea0
    'kTrophyTestEnemyKilled': 6,  # @0x8b8eb0
    'kTrophyTestPlayerStatus': 7,  # @0x8b8ec0
    'kTrophyTestAllRibbons': 8,  # @0x8b8ed0
    'kTrophyTestAllMedals': 9,  # @0x8b8ee0
    'kTrophyTestCompeletedSkillTrees': 10,  # @0x8b8ef0
    'kTrophyTestFaction': 11,  # @0x8b8f88
    'kTrophyTestPlayerLevel': 12,  # @0x8b8f98
    'kTrophyTestEndOfGame': 13,  # @0x8b8fa8
    'kTrophyTestStackAdd': 14,  # @0x8b8fb8
    'kTrophyTestStackDiv': 15,  # @0x8b8fc8
    'kTrophyTestStackPop': 16,  # @0x8b8fd8
    # 'kTrophyTestLifetimeStat': ?  (no registration shape matched)
}

ABILITY_ACTION_TYPE = {
    'kAbilityActionTypeClusterBomb': 1,  # @0x8998c4, 0x89a4d4
    'kAbilityActionTypePrecisionStrike': 2,  # @0x8998ec
    'kAbilityActionTypeSensor': 3,  # @0x899904
    'kAbilityActionTypeGasBombardment': 4,  # @0x899914
    'kAbilityActionTypeStrafingRun': 5,  # @0x899a28, 0x89a69c
    'kAbilityActionTypeGuidedArtillery': 6,  # @0x899a50
}

STRATEGIC_TYPE = {
    'kStrategicTypeNone': 0,  # @0xa9160, 0x899a68
    'kStrategicTypeSensorSweep': 1,  # @0xa917c, 0x899a78
    'kStrategicTypeCharge': 2,  # @0xa9198, 0x899a88
    'kStrategicTypeBlockade': 3,  # @0xa91b4, 0x899a98
    'kStrategicTypeCommsJamming': 4,  # @0xa91d0, 0x899aa8
    'kStrategicTypeRapidResupply': 5,  # @0xa91ec, 0x899abc
    'kStrategicTypeSignalsJamming': 6,  # @0xa9208, 0x899d28, 0x89a324
    'kStrategicTypeRapidRedeploy': 7,  # @0xa9224, 0x899e30, 0x89a1ac
    'kStrategicTypeTacticalStrike': 8,  # @0xa9240, 0x899f48, 0x89a03c
    'kStrategicTypeSupplyLineStrike': 9,  # @0xa9260, 0x899f70
    'kStrategicTypeMax': 10,  # @0xa9280
}

CHAR_MOD = {
    'kCharModNone': 0,  # @0x3f5f88, 0x3f79d4
    'kCharModHealth': 1,  # @0x3f61e8, 0x3f7424
    'kCharModSprintTime': 2,  # @0x3f6300, 0x3f6cd4
    'kCharModParachuteControl': 3,  # @0x3f6328
    'kCharModDamageTaken': 4,  # @0x3f64b0
    'kCharModExplosiveDamageTaken': 5,  # @0x3f64a0
    'kCharModImpactDamageTaken': 6,  # @0x3f6340
    'kCharModChemicalDamageTaken': 7,  # @0x3f6350
    'kCharModFlashBangTime': 8,  # @0x3f6440, 0x3f6e84
    'kCharModResupplyRate': 9,  # @0x3f6468
    'kCharModAutoHeal': 10,  # @0x3f6480
    'kCharModAutoRepair': 11,  # @0x3f6490
    'kCharModMovementSpeed': 12,  # @0x3f64c0
    'kCharModHoldBreathTime': 13,  # @0x3f64d0
    'kCharModDetectionSpeed': 14,  # @0x3f64e0
    'kCharModSecureAndHoldTime': 15,  # @0x3f64f0
    'kCharModAcousticDetectionRange': 16,  # @0x3f6500
    'kCharModDemolitionTime': 17,  # @0x3f6510
    'kCharModIncapacitatedTime': 18,  # @0x3f6520
    'kCharModResuscitatePercent': 19,  # @0x3f6530
    'kCharModRepairAmount': 20,  # @0x3f6540
    'kCharModHealAmount': 21,  # @0x3f6550
    'kCharModStaminaRecovery': 22,  # @0x3f6640, 0x3f6fac
    'kCharModReloadTime': 23,  # @0x3f6668
    'kCharModAssaultRifleReloadTime': 24,  # @0x3f6680
    'kCharModAssaultRifleBarrelWander': 25,  # @0x3f6690
    'kCharModAssaultRifleKnock': 26,  # @0x3f66a0
    'kCharModGrenadeThrowPower': 27,  # @0x3f66b0
    'kCharModGrenadeLauncherReloadTime': 28,  # @0x3f66c0
    'kCharModKnifeReach': 29,  # @0x3f66d0
    'kCharModKnifeSpeed': 30,  # @0x3f66e0
    'kCharModMachineGunReloadTime': 31,  # @0x3f66f0
    'kCharModMachineGunKnock': 32,  # @0x3f6700
    'kCharModRocketLauncherReloadTime': 33,  # @0x3f6710
    'kCharModSideArmRefireTime': 34,  # @0x3f6720
    'kCharModSideArmSwapTime': 35,  # @0x3f6730
    'kCharModSideArmReloadTime': 36,  # @0x3f6740
    'kCharModSniperRifleReloadTime': 37,  # @0x3f6750
    'kCharModSniperRifleBarrelWander': 38,  # @0x3f68b8, 0x3f7284
    'kCharModCloseQuartersReloadTime': 39,  # @0x3f69c0, 0x3f7114
    'kCharModCloseQuartersKnock': 40,  # @0x3f6ac8, 0x3f76bc
}

GLOBAL_MOD = {
    'kGlobalModNone': 0,  # @0xc4834, 0x3ad71c, 0x3adfcc
    'kGlobalModXP': 1,  # @0xc485c, 0x3ad7d0, 0x3adea4
    'kGlobalModTacticalStrikeCD': 2,  # @0xc4880, 0x3ad9e8, 0x3ae140
    'kGlobalModStrategicManeuverCD': 3,  # @0xc48a4, 0x3adaf0, 0x3ae424
    'kGlobalModLeadershipAura': 4,  # @0xc48c8, 0x3adbf8, 0x3ae54c
    'kGlobalModMax': 5,  # @0x3add00, 0x3ae2b4
}

SKILL_SPECIALTY = {
    'kSkillSpecialtyFieldSupport': 0,  # @0xc63e4, 0x8b5550
    'kSkillSpecialtyRapidAssault': 1,  # @0xc6408, 0x8b5564
    'kSkillSpecialtySniper': 2,  # @0xc6428, 0x8b55f0
    'kSkillSpecialtyDirectAction': 3,  # @0xc6448, 0x8b5700, 0x8b604c
    'kSkillSpecialtyCommando': 4,  # @0xc6468, 0x8b5728
}

# 2.12 (mage_g-2.12-svo-http.elf): its own ability numbering (MortarBarrage and ReconUAV added;
# registration 0x6f3448..0x6f35d4, Lua 0x7f714..0x7f8f0, enumvalues.py, 2026-12-01).
ABILITY_ACTION_TYPE_212 = {
    'kAbilityActionTypeClusterBomb': 1,
    'kAbilityActionTypeMortarBarrage': 2,
    'kAbilityActionTypePrecisionStrike': 3,
    'kAbilityActionTypeSensor': 4,
    'kAbilityActionTypeReconUAV': 5,
    'kAbilityActionTypeGasBombardment': 6,
    'kAbilityActionTypeStrafingRun': 7,
    'kAbilityActionTypeGuidedArtillery': 8,
}

# 2.12's CharModifierType (enumvalues.py --python mage_g-2.12 'kCharMod.*', 2026-12-01).
CHAR_MOD_212 = {
    'kCharModNone': 0,  # @0x38c108, 0x38dda4
    'kCharModHealth': 1,  # @0x38c1b8, 0x38df44
    'kCharModSprintTime': 2,  # @0x38c1e0
    'kCharModParachuteControl': 3,  # @0x38c478, 0x38d8d4
    'kCharModDamageTaken': 4,  # @0x38c608
    'kCharModExplosiveDamageTaken': 5,  # @0x38c5f8
    'kCharModImpactDamageTaken': 6,  # @0x38c4a0
    'kCharModChemicalDamageTaken': 7,  # @0x38c4b8
    'kCharModResupplyRate': 8,  # @0x38c4c8
    'kCharModAutoHeal': 9,  # @0x38c5b8, 0x38da0c
    'kCharModAutoRepair': 10,  # @0x38c5e0
    'kCharModMovementSpeed': 11,  # @0x38c618
    'kCharModSprintSpeed': 12,  # @0x38c628
    'kCharModRocketLauncherMoveSpeedFB': 13,  # @0x38c638
    'kCharModRocketLauncherMoveSpeedLR': 14,  # @0x38c648
    'kCharModRocketLauncherRotationRate': 15,  # @0x38c738, 0x38d76c
    'kCharModHoldBreathTime': 16,  # @0x38c760
    'kCharModDetectionSpeed': 17,  # @0x38c778
    'kCharModSecureAndHoldTime': 18,  # @0x38c788
    'kCharModDemolitionTime': 19,  # @0x38ca78
    'kCharModIncapacitatedTime': 20,  # @0x38ca88
    'kCharModStaminaRecovery': 21,  # @0x38ca98
    'kCharModBlindedTime': 22,  # @0x38caa8
    'kCharModReloadTime': 23,  # @0x38cab8
    'kCharModZoomMagnification': 24,  # @0x38cac8
    'kCharModScopeMagnification': 25,  # @0x38cad8
    'kCharModSuppressorSoundSignature': 26,  # @0x38cae8
    'kCharModAssaultRifleReloadTime': 27,  # @0x38caf8
    'kCharModAssaultRifleBarrelWander': 28,  # @0x38cb08
    'kCharModAssaultRifleAccuracy': 29,  # @0x38cb18
    'kCharModAssaultRifleDamage': 30,  # @0x38cb28
    'kCharModAssaultRifleKnock': 31,  # @0x38cb38
    'kCharModAssaultRifleSwapTime': 33,  # @0x38cb48
    'kCharModGrenadeThrowPower': 34,  # @0x38cc38, 0x38e444
    'kCharModGrenadeLauncherReloadTime': 35,  # @0x38cc60
    'kCharModGrenadeLauncherSwapTime': 36,  # @0x38cc78
    'kCharModKnifeReach': 37,  # @0x38cc88
    'kCharModKnifeSpeed': 38,  # @0x38cc98
    'kCharModKnifeDamage': 39,  # @0x38cca8
    'kCharModMachineGunReloadTime': 40,  # @0x38ccb8
    'kCharModMachineGunAccuracy': 41,  # @0x38ccc8
    'kCharModMachineGunDamage': 42,  # @0x38ccd8
    'kCharModMachineGunKnock': 43,  # @0x38cce8
    'kCharModMachineGunSpread': 44,  # @0x38ccf8
    'kCharModMachineGunSwapTime': 45,  # @0x38cd08
    'kCharModRocketLauncherReloadTime': 46,  # @0x38cd18
    'kCharModRocketLauncherSwapTime': 47,  # @0x38cd28
    'kCharModSideArmRefireTime': 48,  # @0x38cd38
    'kCharModSideArmSwapTime': 49,  # @0x38cd48
    'kCharModSideArmReloadTime': 50,  # @0x38ce38, 0x38e5d4
    'kCharModSideArmAccuracy': 51,  # @0x38ce60
    'kCharModSideArmDamage': 52,  # @0x38ce78
    'kCharModSideArmKnock': 53,  # @0x38ce88
    'kCharModSideArmSpread': 54,  # @0x38ce98
    'kCharModSniperRifleReloadTime': 55,  # @0x38cea8
    'kCharModSniperRifleBarrelWander': 56,  # @0x38ceb8
    'kCharModSniperRifleAccuracy': 57,  # @0x38cec8
    'kCharModSniperRifleDamage': 58,  # @0x38ced8
    'kCharModSniperRifleKnock': 59,  # @0x38cee8
    'kCharModSniperRifleSpread': 60,  # @0x38cef8
    'kCharModSniperRifleSwapTime': 61,  # @0x38cf08
    'kCharModSniperRifleRefireTime': 62,  # @0x38cf18
    'kCharModShotgunAccuracy': 63,  # @0x38cf28
    'kCharModShotgunDamage': 64,  # @0x38cf38
    'kCharModShotgunKnock': 65,  # @0x38cf48
    'kCharModShotgunSpread': 66,  # @0x38d038, 0x38e864
    'kCharModShotgunRefireTime': 67,  # @0x38d060
    'kCharModShotgunSwapTime': 68,  # @0x38d078
    'kCharModShotgunReloadTime': 69,  # @0x38d088
    'kCharModSubMachineGunAccuracy': 70,  # @0x38d098
    'kCharModSubMachineGunDamage': 71,  # @0x38d0a8
    'kCharModSubMachineGunKnock': 72,  # @0x38d0b8
    'kCharModSubMachineGunSpread': 73,  # @0x38d0c8
    'kCharModSubMachineGunSwapTime': 74,  # @0x38d0d8
    'kCharModSubMachineGunReloadTime': 75,  # @0x38d0e8
    'kCharModCloseQuartersKnock': 76,  # @0x38d0f8
    'kCharModMineDeploySpeed': 77,  # @0x38d108
    'kCharModGearSwapTime': 78,  # @0x38d118
    'kCharModAcousticDetectionRange': 79,  # @0x38c798
    'kCharModAcousticLocatorBoost': 80,  # @0x38c7a8
    'kCharModAcousticLocatorSquadmateRange': 81,  # @0x38c8f8
    'kCharModFiringTrackingDuration': 82,  # @0x38c948
    'kCharModMotionDetectionRange': 83,  # @0x38c7b8
    'kCharModMotionTrackerDetectionRange': 84,  # @0x38c7c8
    'kCharModMotionTrackerSquadmateRange': 85,  # @0x38c8b8, 0x38e6fc
    'kCharModMotionTrackingDuration': 86,  # @0x38c938
    'kCharModExplosiveDetectorSquadmateRange': 87,  # @0x38c908
    'kCharModExplosiveDetectorDetectionRange': 88,  # @0x38c918
    'kCharModBypassMinesWhileProne': 89,  # @0x38c928
    'kCharModSensorJammerSquadmateRange': 90,  # @0x38c8e0
    'kCharModSensorJammerDetectionSpeed': 91,  # @0x38ca38, 0x38e31c
    'kCharModSensorJammerDetectionLevel': 92,  # @0x38ca60
    'kCharModResuscitatePercent': 93,  # @0x38d128
    'kCharModHealAmount': 94,  # @0x38d138
    'kCharModHealRange': 95,  # @0x38d148
    'kCharModHealRechargeRate': 96,  # @0x38d158
    'kCharModHealSelfAnimRate': 97,  # @0x38d168
    'kCharModRepairAmount': 98,  # @0x38d178
    'kCharModRepairCooldown': 99,  # @0x38d188
    'kCharModRepairKitCharacterDmgAmount': 100,  # @0x38d198
    'kCharModRepairKitVehicleDmgAmount': 101,  # @0x38d1a8
    'kCharModRepairKitObjectiveDmgAmount': 102,  # @0x38d1b8
    'kCharModRepairRange': 103,  # @0x38d1c8
    'kCharModVehicleSpeed': 104,  # @0x38d1d8
    'kCharModVehicleMineResistance': 105,  # @0x38d1e8
    'kCharModVehicleImpactDamage': 106,  # @0x38d1f8
    'kCharModVehicleMinDamageCausingVel': 107,  # @0x38d208
    'kCharModVehicleSmokeScreenRate': 108,  # @0x38d218
    'kCharModVehicleAcousticDetectionRange': 109,  # @0x38d228
    'kCharModVehicleMotionDetectionRange': 110,  # @0x38d238
    'kCharModTurretMinimap': 111,  # @0x38d248
    'kCharModTurretCooldown': 112,  # @0x38d3d8
    'kCharModTurretOverheat': 113,  # @0x38d3f0
    'kCharModTurretShotsToOverheat': 114,  # @0x38d3b0, 0x38eb40
    'kCharModTurretYawSpeed': 115,  # @0x38d400
    'kCharModTurretPitchSpeed': 116,  # @0x38d500, 0x38e9cc
    'kCharModTurretRocketReloadRate': 117,  # @0x38d528
    # 'kCharModAssaultRifleSpread': ?  (no registration shape matched)
    # 'kCharModVehicleAcousticDetection': ?  (no registration shape matched)
    # 'kCharModVehicleMotionDetection': ?  (no registration shape matched)
}

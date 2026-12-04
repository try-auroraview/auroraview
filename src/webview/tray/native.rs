//! Native system tray built on the `tray-icon` crate.

use std::path::PathBuf;

// Use muda re-exported from tray-icon for version compatibility
use tray_icon::menu::{
    CheckMenuItem, Menu, MenuEvent, MenuId, MenuItem, PredefinedMenuItem, Submenu,
};
use tray_icon::{Icon, MouseButton, TrayIcon, TrayIconBuilder, TrayIconEvent};

use super::{TrayError, TrayEvent};
use crate::webview::config::{TrayConfig, TrayMenuItem, TrayMenuItemType};

/// System tray manager
pub struct TrayManager {
    /// The tray icon instance
    tray_icon: Option<TrayIcon>,
    /// Menu item ID to callback mapping
    menu_ids: std::collections::HashMap<MenuId, String>,
}

impl TrayManager {
    /// Create a new tray manager from configuration
    pub fn new(config: &TrayConfig, window_icon: Option<&PathBuf>) -> Result<Self, TrayError> {
        if !config.enabled {
            return Ok(Self {
                tray_icon: None,
                menu_ids: std::collections::HashMap::new(),
            });
        }

        // Load tray icon
        let icon = Self::load_icon(config.icon.as_ref().or(window_icon))?;

        // Build context menu
        let (menu, menu_ids) = Self::build_menu(&config.menu_items)?;

        // Build tray icon
        let mut builder = TrayIconBuilder::new().with_icon(icon);

        if let Some(tooltip) = &config.tooltip {
            builder = builder.with_tooltip(tooltip);
        }

        builder = builder.with_menu(Box::new(menu));

        let tray_icon = builder
            .build()
            .map_err(|e| TrayError::BuildFailed(e.to_string()))?;

        tracing::info!("[Tray] System tray icon created");

        Ok(Self {
            tray_icon: Some(tray_icon),
            menu_ids,
        })
    }

    /// Load icon from path or use default
    fn load_icon(icon_path: Option<&PathBuf>) -> Result<Icon, TrayError> {
        use ::image::GenericImageView;

        // Try custom icon first
        if let Some(path) = icon_path {
            if path.exists() {
                let img = ::image::open(path).map_err(|e| {
                    TrayError::IconLoadFailed(format!("Failed to load icon: {}", e))
                })?;
                let (width, height) = img.dimensions();
                let rgba = img.into_rgba8().into_raw();
                return Icon::from_rgba(rgba, width, height)
                    .map_err(|e| TrayError::IconLoadFailed(e.to_string()));
            }
        }

        // Use embedded default icon
        const DEFAULT_ICON_BYTES: &[u8] = include_bytes!("../../../assets/icons/auroraview-32.png");
        let img = ::image::load_from_memory(DEFAULT_ICON_BYTES).map_err(|e| {
            TrayError::IconLoadFailed(format!("Failed to load default icon: {}", e))
        })?;
        let (width, height) = img.dimensions();
        let rgba = img.into_rgba8().into_raw();
        Icon::from_rgba(rgba, width, height).map_err(|e| TrayError::IconLoadFailed(e.to_string()))
    }

    /// Build menu from configuration
    fn build_menu(
        items: &[TrayMenuItem],
    ) -> Result<(Menu, std::collections::HashMap<MenuId, String>), TrayError> {
        let menu = Menu::new();
        let mut menu_ids = std::collections::HashMap::new();

        for item in items {
            Self::add_menu_item(&menu, item, &mut menu_ids)?;
        }

        Ok((menu, menu_ids))
    }

    /// Add a menu item to the menu
    fn add_menu_item(
        menu: &Menu,
        item: &TrayMenuItem,
        menu_ids: &mut std::collections::HashMap<MenuId, String>,
    ) -> Result<(), TrayError> {
        match &item.item_type {
            TrayMenuItemType::Normal => {
                let menu_item = MenuItem::new(&item.text, item.enabled, None);
                menu_ids.insert(menu_item.id().clone(), item.id.clone());
                menu.append(&menu_item)
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
            TrayMenuItemType::Separator => {
                menu.append(&PredefinedMenuItem::separator())
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
            TrayMenuItemType::Checkbox { checked } => {
                let menu_item = CheckMenuItem::new(&item.text, item.enabled, *checked, None);
                menu_ids.insert(menu_item.id().clone(), item.id.clone());
                menu.append(&menu_item)
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
            TrayMenuItemType::Submenu { items: sub_items } => {
                let submenu = Submenu::new(&item.text, item.enabled);
                for sub_item in sub_items {
                    Self::add_submenu_item(&submenu, sub_item, menu_ids)?;
                }
                menu_ids.insert(submenu.id().clone(), item.id.clone());
                menu.append(&submenu)
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
        }
        Ok(())
    }

    /// Add a menu item to a submenu
    fn add_submenu_item(
        submenu: &Submenu,
        item: &TrayMenuItem,
        menu_ids: &mut std::collections::HashMap<MenuId, String>,
    ) -> Result<(), TrayError> {
        match &item.item_type {
            TrayMenuItemType::Normal => {
                let menu_item = MenuItem::new(&item.text, item.enabled, None);
                menu_ids.insert(menu_item.id().clone(), item.id.clone());
                submenu
                    .append(&menu_item)
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
            TrayMenuItemType::Separator => {
                submenu
                    .append(&PredefinedMenuItem::separator())
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
            TrayMenuItemType::Checkbox { checked } => {
                let menu_item = CheckMenuItem::new(&item.text, item.enabled, *checked, None);
                menu_ids.insert(menu_item.id().clone(), item.id.clone());
                submenu
                    .append(&menu_item)
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
            TrayMenuItemType::Submenu { items: sub_items } => {
                let nested_submenu = Submenu::new(&item.text, item.enabled);
                for sub_item in sub_items {
                    Self::add_submenu_item(&nested_submenu, sub_item, menu_ids)?;
                }
                menu_ids.insert(nested_submenu.id().clone(), item.id.clone());
                submenu
                    .append(&nested_submenu)
                    .map_err(|e| TrayError::MenuBuildFailed(e.to_string()))?;
            }
        }
        Ok(())
    }

    /// Check if tray is enabled
    pub fn is_enabled(&self) -> bool {
        self.tray_icon.is_some()
    }

    /// Return the next pending left-click interaction with the tray icon, if any.
    pub fn poll_tray_event(&self) -> Option<TrayEvent> {
        match TrayIconEvent::receiver().try_recv().ok()? {
            TrayIconEvent::Click {
                button: MouseButton::Left,
                ..
            } => Some(TrayEvent::Click),
            TrayIconEvent::DoubleClick {
                button: MouseButton::Left,
                ..
            } => Some(TrayEvent::DoubleClick),
            _ => None,
        }
    }

    /// Return the configured id of the next clicked menu item, if any.
    pub fn poll_menu_event(&self) -> Option<String> {
        let event = MenuEvent::receiver().try_recv().ok()?;
        self.menu_ids.get(&event.id).cloned()
    }
}

impl Drop for TrayManager {
    fn drop(&mut self) {
        if self.tray_icon.is_some() {
            tracing::info!("[Tray] System tray icon destroyed");
        }
    }
}

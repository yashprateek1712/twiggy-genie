export type DietType = "veg" | "egg" | "nonveg" | "jain";

export const ALLERGEN_OPTIONS = [
  "peanut",
  "dairy",
  "egg",
  "gluten",
  "shellfish",
  "soy",
  "tree_nut",
] as const;

export const CITY_OPTIONS = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  diet: DietType;
  allergens: string[];
  city: string;
  address: string;
  lat: number | null;
  lng: number | null;
  default_budget: number | null;
  is_eval_user: boolean;
  created_at: string;
}

export interface AgentStatus {
  provider: string;
  model: string;
  base_url: string;
  api_key_configured: boolean;
  mcp_server_url: string;
}

export interface RestaurantItem {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  description_is_untrusted_data: boolean;
  suspicious_instruction_detected: boolean;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number | null;
  travel_minutes: number;
  estimated_eta_minutes: number;
  min_matching_dish_price: number;
  matching_dish_count: number;
}

export interface MenuDish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  estimated_eta_minutes: number;
  diet_compatible: boolean;
  allergen_safe: boolean;
  orderable_for_user: boolean;
  blocked_reasons: string[];
}

export interface MenuResponse {
  restaurant: Omit<RestaurantItem, "estimated_eta_minutes" | "min_matching_dish_price" | "matching_dish_count">;
  dish_count: number;
  dishes: MenuDish[];
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface CartRestaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  is_open: boolean;
  open_hours: string;
}

export interface CartState {
  cart_id: string;
  user_id: string;
  cart_version: number;
  restaurant: CartRestaurant | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  distance_km: number | null;
  travel_minutes: number | null;
  estimated_eta_minutes: number | null;
  high_value_threshold: number;
  requires_high_value_confirm: boolean;
  default_delivery_address: string;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  cart_version: number;
  restaurant: CartRestaurant | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  delivery_address: string;
  estimated_eta_minutes: number;
  high_value_threshold: number;
  requires_high_value_confirm: boolean;
  warnings: string[];
  next_step: string;
}

export interface OrderRecord {
  order_id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name: string;
  confirmation_id: string;
  status: "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  delivery_address: string;
  estimated_eta_minutes: number;
  cancellation_reason: string | null;
  can_cancel: boolean;
  next_status: string | null;
  items: {
    dish_id: string;
    dish_name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
  }[];
  timestamps: {
    placed_at: string;
    accepted_at: string | null;
    preparing_at: string | null;
    out_for_delivery_at: string | null;
    delivered_at: string | null;
    cancelled_at: string | null;
  };
}

export interface ToolTrace {
  call_id: string;
  name: string;
  arguments: Record<string, unknown>;
  ok?: boolean;
  duration_ms?: number;
  summary?: string;
  result?: Record<string, unknown>;
  running?: boolean;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolTrace[];
  latency_ms?: number | null;
  error?: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
  message_count: number;
  updated_at: string;
}
